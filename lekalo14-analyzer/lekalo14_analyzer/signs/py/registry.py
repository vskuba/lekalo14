"""Registry: a class or a module keeps objects under a key; one method puts a handed object in, another gives it back."""
import ast
from dataclasses import dataclass

from ...sign_groups import add
from ...signs_py import (annotation_info, function_type, last_name, method_parameters, module_nodes, nodes_of,
                         own_property, parsed_annotation, plain_data, type_params)

MAP_HEADS = ('dict', 'Dict', 'Mapping', 'MutableMapping', 'DefaultDict', 'OrderedDict', 'ChainMap', 'defaultdict')


def map_head(node):
    return last_name(node) in MAP_HEADS


def map_annotation(node):
    node = parsed_annotation(node)
    if node is None:
        return False
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return map_annotation(node.left) or map_annotation(node.right)
    if isinstance(node, ast.Subscript) and last_name(node.value) in ('Optional', 'Union', 'Annotated'):
        inner = node.slice
        return any(map_annotation(one) for one in (inner.elts if isinstance(inner, ast.Tuple) else [inner]))
    return isinstance(node, ast.Subscript) and map_head(node.value)


def map_value_annotation(node, resolver):
    """The type of the values of a map annotation, when it is a single object or function and not a collection."""
    node = parsed_annotation(node)
    if node is None:
        return None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        for side in (node.left, node.right):
            found = map_value_annotation(side, resolver)
            if found:
                return found
        return None
    if isinstance(node, ast.Subscript) and last_name(node.value) in ('Optional', 'Union', 'Annotated'):
        inner = node.slice
        for one in (inner.elts if isinstance(inner, ast.Tuple) else [inner]):
            found = map_value_annotation(one, resolver)
            if found:
                return found
        return None
    if isinstance(node, ast.Subscript) and map_head(node.value):
        inner = node.slice
        elts = inner.elts if isinstance(inner, ast.Tuple) else [inner]
        if len(elts) < 2:
            return None
        base, item, collection = annotation_info(elts[1], resolver)
        if collection:
            return None
        return base or item
    return None


def map_value_is_collection(node, resolver):
    """Whether a map annotation says its values are a collection, not one object or function."""
    node = parsed_annotation(node)
    if node is None:
        return False
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return map_value_is_collection(node.left, resolver) or map_value_is_collection(node.right, resolver)
    if isinstance(node, ast.Subscript) and last_name(node.value) in ('Optional', 'Union', 'Annotated'):
        inner = node.slice
        return any(map_value_is_collection(one, resolver)
                   for one in (inner.elts if isinstance(inner, ast.Tuple) else [inner]))
    if isinstance(node, ast.Subscript) and map_head(node.value):
        inner = node.slice
        elts = inner.elts if isinstance(inner, ast.Tuple) else [inner]
        if len(elts) < 2:
            return False
        return annotation_info(elts[1], resolver)[2]
    return False


def param_annotations(function):
    found = {}
    args = function.args
    for one in args.posonlyargs + args.args + args.kwonlyargs:
        if one.arg not in ('self', 'cls'):
            found[one.arg] = one.annotation
    if args.vararg is not None:
        found[args.vararg.arg] = args.vararg.annotation
    if args.kwarg is not None:
        found[args.kwarg.arg] = args.kwarg.annotation
    return found


def local_assignments_in(nodes):
    """Local names with the expressions assigned to them, from already collected nodes."""
    found = {}
    for node in nodes:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    found.setdefault(target.id, []).append(node.value)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
            found.setdefault(node.target.id, []).append(node.value)
        elif isinstance(node, ast.NamedExpr) and isinstance(node.target, ast.Name):
            found.setdefault(node.target.id, []).append(node.value)
    return found


def local_assignments(method):
    """Local names of a method with the expressions assigned to them, in source order."""
    return local_assignments_in(nodes_of(method.body))


def one_source(node, sources):
    """Names of parameters or locals the expression is built of; None when two of them are mixed."""
    found = set()
    for one in ast.walk(node):
        if isinstance(one, ast.Name) and one.id in sources:
            found.add(one.id)
    if len(found) != 1:
        return None
    return found.pop()


def key_ok(node, params, locals_map, resolver, seen=frozenset()):
    """A key is a parameter, or read from the kept object; a call may pass one source through, never join several."""
    if node is None:
        return False
    if isinstance(node, ast.Name):
        name = node.id
        if name in locals_map and name not in seen:
            if any(key_ok(value, params, locals_map, resolver, seen | {name}) for value in locals_map[name]):
                return True
        return name in params
    if isinstance(node, ast.Attribute):
        return isinstance(node.value, ast.Name) and node.value.id in params
    if isinstance(node, ast.Call):
        func = node.func
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id in params:
            return True  # read off the kept object, e.g. key.get_id()
        sources = set(params) | set(locals_map)
        inner = one_source(node, sources)
        if inner is None:
            return False
        probe = ast.Name(id=inner, lineno=node.lineno, col_offset=node.col_offset)
        return key_ok(probe, params, locals_map, resolver, seen | {inner})
    if isinstance(node, ast.BoolOp):
        return any(key_ok(one, params, locals_map, resolver, seen) for one in node.values)
    if isinstance(node, ast.BinOp):
        return key_ok(node.left, params, locals_map, resolver, seen) or key_ok(node.right, params, locals_map, resolver, seen)
    if isinstance(node, ast.IfExp):
        return key_ok(node.body, params, locals_map, resolver, seen) or key_ok(node.orelse, params, locals_map, resolver, seen)
    if isinstance(node, ast.Subscript):
        return key_ok(node.value, params, locals_map, resolver, seen)
    return False


def class_check(node, name, resolver, class_names):
    """Whether a class expression names a class, or a class given as a parameter."""
    if isinstance(node, ast.Name):
        if node.id == name:
            return False
        return node.id[:1].isupper() or resolver.resolve_name(node.id) in class_names
    if isinstance(node, ast.Attribute):
        resolved = resolver.resolve_dotted(node)
        return resolved in class_names or last_name(node)[:1].isupper()
    if isinstance(node, (ast.Tuple, ast.List)):
        return any(class_check(one, name, resolver, class_names) for one in node.elts)
    return False


def checks_isinstance(nodes, name, resolver, class_names):
    for node in nodes:
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Name) and func.id in ('isinstance', 'issubclass') and len(node.args) >= 2:
            first, second = node.args[0], node.args[1]
            if isinstance(first, ast.Name) and first.id == name and class_check(second, name, resolver, class_names):
                return True
    return False


def reads_attribute(nodes, name):
    for node in nodes:
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == name:
            return True
    return False


def indexing_protocol(method):
    """The language's own container protocol: __getitem__, __setitem__ and their kin."""
    return method.name.startswith('__') and method.name.endswith('__')


def embeds_self(node):
    """Whether a created entry is handed the maker: self (or cls) goes inside it — a node of its own tree."""
    return any(isinstance(one, ast.Name) and one.id in ('self', 'cls') for one in ast.walk(node))


def return_gives(value, field, params, locals_map, resolver):
    """The key of a direct return from a map field, or None."""
    if field is None:
        map_value = None
        if isinstance(value, ast.Subscript) and isinstance(value.value, ast.Name) and value.value.id == 'self':
            map_value = value
        elif (isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute) and value.func.attr == 'get'
              and isinstance(value.func.value, ast.Name) and value.func.value.id == 'self' and value.args):
            if len(value.args) == 1 or (len(value.args) == 2 and isinstance(value.args[1], ast.Constant)
                                        and value.args[1].value is None):
                map_value = value
        if map_value is None:
            return None
        key = map_value.slice if isinstance(map_value, ast.Subscript) else map_value.args[0]
        return key if key_ok(key, params, locals_map, resolver) else None
    if isinstance(value, ast.Subscript) and isinstance(value.value, ast.Attribute) \
            and own_property(value.value) == field:
        return value.slice if key_ok(value.slice, params, locals_map, resolver) else None
    if (isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute)
            and value.func.attr == 'get' and isinstance(value.func.value, ast.Attribute)
            and own_property(value.func.value) == field and value.args):
        if len(value.args) == 1 or (len(value.args) == 2 and isinstance(value.args[1], ast.Constant)
                                    and value.args[1].value is None):
            return value.args[0] if key_ok(value.args[0], params, locals_map, resolver) else None
    return None


@dataclass
class MapState:
    """The maps of a class being read and what the methods put into or take out of them."""
    map_fields: set
    bad_fields: set
    field_notes: dict
    puts: list
    gives: list
    touched: set
    mutated: dict


@dataclass
class MethodContext:
    """One method being scanned: its parameters, local assignments and the class maps."""
    method: object
    params: set
    param_notes: dict
    locals_map: dict
    resolver: object
    map_class: bool


def dict_value(value):
    """Whether an expression builds a map literal or dict(...)."""
    return isinstance(value, ast.Dict) or (
        isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == 'dict')


def method_notes(method):
    """Parameter annotations of a method, by parameter name."""
    return {arg.arg: arg.annotation for arg in
            method.args.posonlyargs + method.args.args + method.args.kwonlyargs}


def class_body_notes(node, resolver):
    """Map fields, badly typed fields and field notes declared in a class body."""
    map_fields = set()
    bad_fields = set()
    field_notes = {}
    for child in node.body:
        if isinstance(child, ast.AnnAssign) and isinstance(child.target, ast.Name):
            if map_annotation(child.annotation):
                map_fields.add(child.target.id)
                if map_value_is_collection(child.annotation, resolver):
                    bad_fields.add(child.target.id)
            field_notes.setdefault(child.target.id, []).append(child.annotation)
        elif isinstance(child, ast.Assign):
            for target in child.targets:
                if isinstance(target, ast.Name) and dict_value(child.value):
                    map_fields.add(target.id)
                    field_notes.setdefault(target.id, []).append(child.value)
    return map_fields, bad_fields, field_notes


def touch_own_field(target, state):
    """Touch the own field a target writes to."""
    prop = own_property(target)
    if prop:
        state.touched.add(prop)


def scan_ann_assign(one, ctx, state):
    """Record a method annotation on an own field or a subscript."""
    prop = own_property(one.target)
    if prop:
        if map_annotation(one.annotation):
            state.map_fields.add(prop)
            if map_value_is_collection(one.annotation, ctx.resolver):
                state.bad_fields.add(prop)
        state.field_notes.setdefault(prop, []).append(one.annotation)
        state.touched.add(prop)
    elif isinstance(one.target, ast.Subscript) and own_property(one.target.value):
        state.touched.add(own_property(one.target.value))


def assign_target_own(target, value, ctx, state):
    """Record an assignment to an own field: map kind, notes and touch."""
    prop = own_property(target)
    if not prop:
        return
    if dict_value(value):
        state.map_fields.add(prop)
    elif (isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute)
          and value.func.attr == 'copy' and own_property(value.func.value) in state.map_fields):
        state.map_fields.add(prop)
    if isinstance(value, ast.Name) and map_annotation(ctx.param_notes.get(value.id)):
        state.map_fields.add(prop)
        note = ctx.param_notes[value.id]
        if map_value_is_collection(note, ctx.resolver):
            state.bad_fields.add(prop)
        state.field_notes.setdefault(prop, []).append(note)
    state.field_notes.setdefault(prop, []).append(value)
    state.touched.add(prop)


def assign_target_subscript(target, value, ctx, state, line):
    """Record a subscript assignment as a put or a touch of the class map."""
    field = own_property(target.value)
    is_self_map = ctx.map_class and isinstance(target.value, ast.Name) and target.value.id == 'self'
    if field is None and not is_self_map:
        return
    if field is not None:
        state.map_fields.add(field)
        state.touched.add(field)
    if key_ok(target.slice, ctx.params, ctx.locals_map, ctx.resolver) and not indexing_protocol(ctx.method):
        state.puts.append((field, target.slice, value, ctx.method, line))


def scan_assign(one, ctx, state):
    """Scan an assignment for map fields, notes, puts and touches."""
    for target in one.targets:
        assign_target_own(target, one.value, ctx, state)
        if isinstance(target, ast.Subscript):
            assign_target_subscript(target, one.value, ctx, state, one.lineno)
        elif isinstance(target, ast.Attribute):
            touch_own_field(target, state)


def scan_aug_assign(one, state):
    """Touch the map field an augmented assignment writes to."""
    target = one.target
    if isinstance(target, ast.Subscript):
        field = own_property(target.value)
        if field is not None:
            state.touched.add(field)
    elif isinstance(target, ast.Attribute):
        touch_own_field(target, state)


def scan_delete(one, state):
    """Touch the map fields a delete statement writes to."""
    for target in one.targets:
        if isinstance(target, ast.Subscript):
            field = own_property(target.value)
            if field is not None:
                state.touched.add(field)
        elif isinstance(target, ast.Attribute):
            touch_own_field(target, state)


def record_setdefault(prop, args, ctx, state, line):
    """Record a setdefault put when its key is a parameter or read from the kept object."""
    if key_ok(args[0], ctx.params, ctx.locals_map, ctx.resolver) and not indexing_protocol(ctx.method):
        state.puts.append((prop, args[0], args[1], ctx.method, line))


def scan_call(one, ctx, state):
    """Record map calls: setdefault puts, map field detection and touches."""
    prop = own_property(one.func.value)
    if prop:
        if one.func.attr in ('get', 'setdefault', 'update', 'pop'):
            state.map_fields.add(prop)
        if one.func.attr == 'setdefault' and len(one.args) >= 2:
            record_setdefault(prop, one.args, ctx, state, one.lineno)
        if one.func.attr in ('setdefault', 'update', 'pop', 'popitem', 'clear'):
            state.touched.add(prop)
    elif (ctx.map_class and isinstance(one.func.value, ast.Name) and one.func.value.id == 'self'
          and one.func.attr == 'setdefault' and len(one.args) >= 2):
        record_setdefault(None, one.args, ctx, state, one.lineno)


def scan_return(one, ctx, state):
    """Record the keys a return hands back from a class map."""
    if one.value is None:
        return
    fields = state.map_fields | {None} if ctx.map_class else state.map_fields
    for field in fields:
        key = return_gives(one.value, field, ctx.params, ctx.locals_map, ctx.resolver)
        if key is not None:
            state.gives.append((field, ctx.method, one.lineno))


def scan_method(method, resolver, map_class, state):
    """Scan one method for map writes, puts and returns."""
    nodes = list(nodes_of(method.body))
    ctx = MethodContext(method, set(method_parameters(method)), method_notes(method),
                        local_assignments_in(nodes), resolver, map_class)
    state.touched = set()
    for one in nodes:
        if isinstance(one, ast.AnnAssign):
            scan_ann_assign(one, ctx, state)
        elif isinstance(one, ast.Assign):
            scan_assign(one, ctx, state)
        elif isinstance(one, ast.AugAssign):
            scan_aug_assign(one, state)
        elif isinstance(one, ast.Delete):
            scan_delete(one, state)
        elif isinstance(one, ast.Call) and isinstance(one.func, ast.Attribute):
            scan_call(one, ctx, state)
        elif isinstance(one, ast.Return):
            scan_return(one, ctx, state)
    state.mutated[method] = state.touched


def keep_puts(puts, state):
    """Puts of a class map field, not of __dict__ or a badly typed field."""
    kept = [one for one in puts if one[0] is None or (one[0] in state.map_fields and one[0] != '__dict__')]
    return [one for one in kept if one[0] is None or one[0] not in state.bad_fields]


def keep_gives(gives, state, puts, map_class, line):
    """Returns of a class map field, adding the implicit constructor give of a map subclass."""
    kept = [one for one in gives if one[0] is None or (one[0] in state.map_fields and one[0] != '__dict__')]
    kept = [one for one in kept if one[0] is None or not (state.mutated.get(one[1], set()) & state.map_fields)]
    if map_class and not kept and puts:
        kept.append((None, None, line))
    return kept


def put_candidates(field, reader, full, field_notes, bad_fields, resolver):
    """The candidate value types of a put, in the order the reader proves them."""
    candidates = []
    declared = []
    if field is None:
        return candidates, declared
    info = reader.class_fields.get(full, {}).get(field)
    if info and info[2] and info[1]:
        candidates.append(info[1])
    for note in field_notes.get(field, []):
        found = map_value_annotation(note, resolver)
        if found:
            candidates.append(found)
            declared.append(found)
    if info and info[2] and info[1] and field not in bad_fields:
        candidates.append(info[1])
    return candidates, declared


@dataclass
class ModuleState:
    """What the functions of a module put into and give from its maps."""
    dicts: set
    dict_notes: dict
    puts: list
    gives: list
    touched: set
    local_gives: list


@dataclass
class ModuleFunction:
    """One function being read: its annotations, parameters, locals, outer function and decorator flag."""
    function: object
    outer: object
    annotations: dict
    params: set
    own_params: set
    locals_map: dict
    dicts: set
    resolver: object
    decorator: bool


@dataclass
class ModuleRead:
    """One module being read: its name, file, resolver, decorator names and found list."""
    found: list
    module: str
    rel: str
    resolver: object
    decorator_names: set


@dataclass
class ModulePut:
    """A put into a module map by one function with its context."""
    dict_name: str
    key: object
    value: object
    outer: object
    line: int
    annotations: dict
    decorator: bool
    function: object
    locals_map: dict


def module_dicts(tree):
    """Module-level maps, with notes of their declared value types."""
    dicts = set()
    dict_notes = {}
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if map_annotation(node.annotation):
                dicts.add(node.target.id)
                dict_notes.setdefault(node.target.id, []).append(node.annotation)
            if isinstance(node.value, ast.Dict):
                dicts.add(node.target.id)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and dict_value(node.value):
                    dicts.add(target.id)
                    dict_notes.setdefault(target.id, []).append(node.value)
    return dicts, dict_notes


def module_functions(body):
    """Functions of a module, including nested ones, with their enclosing functions."""
    functions = []

    def collect(nodes, ancestors):
        for node in nodes:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                functions.append((node, ancestors))
                collect(node.body, ancestors + [node])
            elif isinstance(node, ast.ClassDef):
                continue
            else:
                for field, value in ast.iter_fields(node):
                    if isinstance(value, list):
                        collect([one for one in value if isinstance(one, ast.stmt)], ancestors)
                    elif isinstance(value, ast.stmt):
                        collect([value], ancestors)

    collect(body, [])
    return functions


def module_decorator_names(tree):
    """Names used as decorators on functions and classes of a module."""
    names = set()
    for node in module_nodes(tree.body):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        for decorator in node.decorator_list:
            target = decorator.func if isinstance(decorator, ast.Call) else decorator
            name = last_name(target)
            if name:
                names.add(name)
    return names


def function_context(function, ancestors, dicts, resolver, nodes):
    """Annotations, parameters, locals and decorator flag of a module function."""
    scope = ancestors + [function]
    annotations = {}
    for one in scope:
        annotations.update(param_annotations(one))
    outer = scope[0]
    nested = len(scope) > 1
    return ModuleFunction(
        function=function,
        outer=outer,
        annotations=annotations,
        params=set(annotations),
        own_params=set(param_annotations(function)),
        locals_map=local_assignments_in(nodes),
        dicts=dicts,
        resolver=resolver,
        decorator=nested and returns_named_function(outer, function.name),
    )


def module_put(dict_name, key, value, ctx, line):
    """A put into a module map by a function with its context."""
    return ModulePut(dict_name, key, value, ctx.outer, line, ctx.annotations,
                     ctx.decorator, ctx.function, ctx.locals_map)


def touch_named_map(node, ctx, state):
    """Touch a module map named by a target or receiver expression."""
    name = target_name(node)
    if name in ctx.dicts:
        state.touched.add(name)


def module_assign_put(target, value, ctx, state, line):
    """Record a module map subscript assignment as a put when its key fits."""
    if not (isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name)
            and target.value.id in ctx.dicts):
        return
    if key_ok(target.slice, ctx.params, ctx.locals_map, ctx.resolver):
        state.puts.append(module_put(target.value.id, target.slice, value, ctx, line))


def scan_module_assign(one, ctx, state):
    """Scan a module function assignment for map puts and touches."""
    for target in one.targets:
        module_assign_put(target, one.value, ctx, state, one.lineno)
        touch_named_map(target, ctx, state)


def module_setdefault_put(one, ctx, state):
    """Record a module map setdefault put when its key fits."""
    if key_ok(one.args[0], ctx.params, ctx.locals_map, ctx.resolver):
        state.puts.append(module_put(one.func.value.id, one.args[0], one.args[1], ctx, one.lineno))


def scan_module_call(one, ctx, state):
    """Scan a call for module map setdefault puts and touches."""
    if (one.func.attr == 'setdefault' and isinstance(one.func.value, ast.Name)
            and one.func.value.id in ctx.dicts and len(one.args) >= 2):
        module_setdefault_put(one, ctx, state)
    if one.func.attr in ('setdefault', 'update', 'pop', 'popitem', 'clear'):
        touch_named_map(one.func.value, ctx, state)


def module_return_subscript(value, ctx, line, local_gives):
    """Record a module map subscript return when its key is an own parameter or local."""
    if not (isinstance(value, ast.Subscript) and isinstance(value.value, ast.Name)
            and value.value.id in ctx.dicts):
        return False
    if key_ok(value.slice, ctx.own_params, ctx.locals_map, ctx.resolver):
        local_gives.append((value.value.id, value.slice, ctx.function, line))
    return True


def module_return_get(value, ctx, line, local_gives):
    """Record a module map get return when its key is an own parameter or local."""
    if not (isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute)
            and value.func.attr == 'get' and isinstance(value.func.value, ast.Name)
            and value.func.value.id in ctx.dicts and value.args):
        return
    if not (len(value.args) == 1 or (len(value.args) == 2 and isinstance(value.args[1], ast.Constant)
                                     and value.args[1].value is None)):
        return
    if key_ok(value.args[0], ctx.own_params, ctx.locals_map, ctx.resolver):
        local_gives.append((value.func.value.id, value.args[0], ctx.function, line))


def scan_module_return(one, ctx, state):
    """Record module map subscript and get returns when their keys fit."""
    if module_return_subscript(one.value, ctx, one.lineno, state.local_gives):
        return
    module_return_get(one.value, ctx, one.lineno, state.local_gives)


def touch_deleted_maps(targets, ctx, state):
    """Touch the module maps a delete statement removes from."""
    for target in targets:
        touch_named_map(target, ctx, state)


def scan_module_function(function, ancestors, state, resolver):
    """Scan one module function and keep its gives only when it does not touch the maps."""
    nodes = list(nodes_of(function.body))
    ctx = function_context(function, ancestors, state.dicts, resolver, nodes)
    state.touched = set()
    state.local_gives = []
    for one in nodes:
        if isinstance(one, ast.Assign):
            scan_module_assign(one, ctx, state)
        elif isinstance(one, (ast.AnnAssign, ast.AugAssign)):
            touch_named_map(one.target, ctx, state)
        elif isinstance(one, ast.Delete):
            touch_deleted_maps(one.targets, ctx, state)
        elif isinstance(one, ast.Call) and isinstance(one.func, ast.Attribute):
            scan_module_call(one, ctx, state)
        elif isinstance(one, ast.Return) and one.value is not None:
            scan_module_return(one, ctx, state)
    if not (state.touched & ctx.dicts):
        state.gives.extend(state.local_gives)


def module_dict_candidates(dict_name, dict_notes, resolver):
    """The value types declared by the notes of a module map."""
    candidates = []
    for note in dict_notes.get(dict_name, []):
        found = map_value_annotation(note, resolver)
        if found:
            candidates.append(found)
    return candidates


def module_put_names(sign, put, candidates, reading):
    """The type names of a module put value, and whether a hand or decorator vouches for it."""
    params = set(param_annotations(put.function))
    method_nodes = list(nodes_of(put.function.body))
    structural, names = sign.value_ok(put.value, params, put.locals_map, method_nodes, put.annotations,
                                      candidates, reading.resolver, set(), declared=candidates)
    named = put.decorator or put.outer.name in reading.decorator_names
    if not (structural or names):
        if named:
            names = {'types.FunctionType'}
        else:
            return None, False
    if not any(sign.type_candidates([one]) for one in sorted(names)):
        return None, False
    return names, structural or named


def record_module_matches(reading, put, names, handed, gives):
    """Append a record for every function that gives the same module map."""
    for give_dict, give_key, give_func, line in gives:
        if give_dict != put.dict_name or give_func is put.outer:
            continue
        parts = {reading.module + '.' + put.outer.name if reading.module else put.outer.name,
                 reading.module + '.' + give_func.name if reading.module else give_func.name}
        name = reading.module + '.' + put.dict_name if reading.module else put.dict_name
        reading.found.append((name, reading.rel, line, parts, handed, names))


class Sign:
    """The Registry sign of Python."""

    def __init__(self):
        self.found = []  # (name, file, line, parts, structural, type names)
        self.type_params = set()
        self.classes_all = set()
        self.modules_all = set()
        self.imports = {}

    def read(self, reader, tree, module, rel, resolver):
        self.modules_all.add(module)
        self.classes_all.update(full for _, full in reader.classes)
        self.type_params = type_params(tree, module, resolver)
        self.imports[module] = dict(resolver.aliases)
        self.read_classes(reader, tree, module, rel, resolver)
        self.read_module(tree, module, rel, resolver)

    def name_shown(self, name):
        """A class of the project, named directly or through the imports of its modules."""
        if not name:
            return False
        seen = set()
        while name not in self.classes_all and name not in seen:
            seen.add(name)
            head, _, attr = name.rpartition('.')
            if not head or head not in self.modules_all:
                return True  # a type from outside the project: its own name is the proof
            target = self.imports.get(head, {}).get(attr)
            if not target or target == name:
                return False  # a name inside a project module that names no class there
            name = target
        return name in self.classes_all

    def object_type(self, name):
        if not name:
            return False
        if name in self.type_params or name.split('.', 1)[0] == '_typeshed':
            return False
        if function_type(name):
            return True
        return not plain_data(name)

    def type_candidates(self, candidates):
        for one in candidates:
            if one and function_type(one):
                return one
        for one in candidates:
            if one and self.object_type(one):
                return one
        return None

    def annotation_value(self, annotation, resolver):
        """The object or function a parameter annotation names, if it is not a collection."""
        if annotation is None:
            return None
        base, item, collection = annotation_info(annotation, resolver)
        if collection:
            return None
        candidate = base or item
        return candidate if candidate and self.object_type(candidate) else None

    def field_candidates(self, field, reader, full, field_notes, resolver):
        candidates = []
        info = reader.class_fields.get(full, {}).get(field)
        if info and info[2] and info[1]:
            candidates.append(info[1])
        for note in field_notes.get(field, []):
            found = map_value_annotation(note, resolver)
            if found:
                candidates.append(found)
        return candidates

    def value_ok(self, node, params, locals_map, method_nodes, method_annotation, field_candidates,
                 resolver, class_names, seen=frozenset(), declared=()):
        """What proves the kept thing an object: (True from a hand, the type names that vouch for it)."""
        if isinstance(node, ast.Name):
            name = node.id
            if name in params:
                structural = False
                names = set()
                found = self.annotation_value(method_annotation.get(name), resolver)
                if found:
                    names.add(found)
                for candidate in field_candidates:
                    if self.object_type(candidate):
                        names.add(candidate)
                if reads_attribute(method_nodes, name):
                    structural = True
                if checks_isinstance(method_nodes, name, resolver, class_names):
                    structural = True
                return structural, names
            if name in locals_map and name not in seen:
                merge = (False, set())
                for value in locals_map[name]:
                    inner = self.value_ok(value, params, locals_map, method_nodes, method_annotation,
                                         field_candidates, resolver, class_names, seen | {name}, declared)
                    merge = (merge[0] or inner[0], merge[1] | inner[1])
                return merge
            return False, set()
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id in params \
                    or isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id in params:
                return True, set()  # a factory handed in as a parameter gives an object from outside
            if embeds_self(node):
                return False, set()  # the entry is made a part of the maker itself, nothing is kept from outside
            # the class builds the entry itself: only a map that says its kind by annotation keeps objects here
            return False, {one for one in declared if self.object_type(one)}
        if isinstance(node, ast.IfExp):
            left = self.value_ok(node.body, params, locals_map, method_nodes, method_annotation,
                                 field_candidates, resolver, class_names, seen, declared)
            right = self.value_ok(node.orelse, params, locals_map, method_nodes, method_annotation,
                                  field_candidates, resolver, class_names, seen, declared)
            return left[0] or right[0], left[1] | right[1]
        if isinstance(node, ast.BoolOp):
            structural = False
            names = set()
            for one in node.values:
                inner = self.value_ok(one, params, locals_map, method_nodes, method_annotation,
                                      field_candidates, resolver, class_names, seen, declared)
                structural = structural or inner[0]
                names = names | inner[1]
            return structural, names
        return False, set()

    def read_classes(self, reader, tree, module, rel, resolver):
        class_names = {full for _, full in reader.classes}
        for node, full in reader.classes:
            methods = [one for one in node.body if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))]
            map_class = any(map_head(base) for base in node.bases)
            map_fields, bad_fields, field_notes = class_body_notes(node, resolver)
            state = MapState(map_fields, bad_fields, field_notes, [], [], set(), {})
            for method in methods:
                scan_method(method, resolver, map_class, state)
            puts = keep_puts(state.puts, state)
            gives = keep_gives(state.gives, state, puts, map_class, node.lineno)
            for field, key, value, put_method, _ in puts:
                candidates, declared = put_candidates(field, reader, full, state.field_notes,
                                                      state.bad_fields, resolver)
                params = set(method_parameters(put_method))
                param_notes = method_notes(put_method)
                locals_map = local_assignments(put_method)
                method_nodes = list(nodes_of(put_method.body))
                structural, names = self.value_ok(value, params, locals_map, method_nodes, param_notes,
                                                  candidates, resolver, class_names, declared=declared)
                if not (structural or names):
                    continue
                for give_field, give_method, line in gives:
                    if give_field != field or give_method is put_method:
                        continue
                    self.found.append((full, rel, line, {full}, structural, names))

    def read_module(self, tree, module, rel, resolver):
        dicts, dict_notes = module_dicts(tree)
        if not dicts:
            return
        reading = ModuleRead(self.found, module, rel, resolver, module_decorator_names(tree))
        state = ModuleState(dicts, dict_notes, [], [], set(), [])
        for function, ancestors in module_functions(tree.body):
            scan_module_function(function, ancestors, state, resolver)
        for put in state.puts:
            candidates = module_dict_candidates(put.dict_name, dict_notes, reading.resolver)
            names, handed = module_put_names(self, put, candidates, reading)
            if names is None:
                continue
            record_module_matches(reading, put, names, handed, state.gives)

    def join(self, records, types):
        self.modules_all.update(one['name'] for one in records if one['kind'] == 'module')
        self.classes_all.update(types.all)
        seen = set()
        for name, rel, line, parts, structural, names in self.found:
            if name in seen:
                continue
            if not structural and not any(self.name_shown(one) for one in names):
                continue  # a name that hides a plain alias in the project is no proof of an object
            seen.add(name)
            home = types.all.get(name)
            if home is None:
                home = next((one for one in records if one['name'] == name), None)
            if home is None:
                owner = name.rsplit('.', 1)[0]
                home = next((one for one in records if one['name'] == owner), None)
            if home is None:
                continue
            add(home, 'registry', name, rel, line, parts)


# These helpers are kept here for the module reader below.
def target_name(target):
    """The map or field a target writes to."""
    node = target
    while isinstance(node, (ast.Subscript, ast.Attribute)):
        prop = own_property(node)
        if prop:
            return prop
        node = node.value
    return node.id if isinstance(node, ast.Name) else None


def returns_named_function(outer, name):
    """Whether an outer function gives back its nested function of this name."""
    for one in nodes_of(outer.body):
        if isinstance(one, ast.Return) and isinstance(one.value, ast.Name) and one.value.id == name:
            return True
    return False
