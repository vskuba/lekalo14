"""Registry: a class or a module keeps objects under a key; one method puts a handed object in, another gives it back."""
import ast

from ...sign_groups import add
from ...signs_py import (annotation_info, function_type, last_name, method_parameters, nodes_of,
                         own_property, parsed_annotation, plain_data)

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


def module_nodes(body):
    """Nodes of module and class bodies, without entering function bodies."""
    stack = list(reversed(body))
    while stack:
        node = stack.pop()
        yield node
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        stack.extend(reversed(list(ast.iter_child_nodes(node))))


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


class Sign:
    """The Registry sign of Python."""

    def __init__(self):
        self.found = []  # (name, file, line, parts, structural, type names)
        self.type_params = set()
        self.classes_all = set()
        self.modules_all = set()

    def read(self, reader, tree, module, rel, resolver):
        self.modules_all.add(module)
        self.classes_all.update(full for _, full in reader.classes)
        self.type_params = self.find_type_params(tree, module, resolver)
        self.read_classes(reader, tree, module, rel, resolver)
        self.read_module(tree, module, rel, resolver)

    def name_shown(self, name):
        """A type that resolves into a module of the project but names no class there is a hidden alias, no proof."""
        if not name:
            return False
        if name in self.classes_all:
            return True
        head = name.rsplit('.', 1)[0]
        return head not in self.modules_all

    def find_type_params(self, tree, module, resolver):
        found = set()
        for node in module_nodes(tree.body):
            if isinstance(node, ast.Assign):
                targets, value = node.targets, node.value
            elif isinstance(node, ast.AnnAssign):
                targets, value = [node.target], node.value
            else:
                continue
            if not isinstance(value, ast.Call):
                continue
            if last_name(value.func) not in ('TypeVar', 'ParamSpec', 'TypeVarTuple'):
                continue
            for target in targets:
                if isinstance(target, ast.Name):
                    full = resolver.resolve_name(target.id) or (module + '.' + target.id if module else target.id)
                    found.add(full)
        return found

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
                        if isinstance(target, ast.Name) and (
                                isinstance(child.value, ast.Dict) or (
                                    isinstance(child.value, ast.Call) and isinstance(child.value.func, ast.Name)
                                    and child.value.func.id == 'dict')):
                            map_fields.add(target.id)
                            field_notes.setdefault(target.id, []).append(child.value)
            puts = []
            gives = []
            mutated = {}
            for method in methods:
                params = set(method_parameters(method))
                param_notes = {arg.arg: arg.annotation for arg in
                               method.args.posonlyargs + method.args.args + method.args.kwonlyargs}
                nodes = list(nodes_of(method.body))
                locals_map = local_assignments_in(nodes)
                touched = set()
                for one in nodes:
                    if isinstance(one, ast.AnnAssign):
                        prop = own_property(one.target)
                        if prop:
                            if map_annotation(one.annotation):
                                map_fields.add(prop)
                                if map_value_is_collection(one.annotation, resolver):
                                    bad_fields.add(prop)
                            field_notes.setdefault(prop, []).append(one.annotation)
                            touched.add(prop)
                        elif isinstance(one.target, ast.Subscript) and own_property(one.target.value):
                            touched.add(own_property(one.target.value))
                    elif isinstance(one, ast.Assign):
                        for target in one.targets:
                            prop = own_property(target)
                            if prop:
                                if isinstance(one.value, ast.Dict) or (
                                        isinstance(one.value, ast.Call) and isinstance(one.value.func, ast.Name)
                                        and one.value.func.id == 'dict'):
                                    map_fields.add(prop)
                                elif (isinstance(one.value, ast.Call) and isinstance(one.value.func, ast.Attribute)
                                      and one.value.func.attr == 'copy'
                                      and own_property(one.value.func.value) in map_fields):
                                    map_fields.add(prop)
                                if isinstance(one.value, ast.Name) and map_annotation(param_notes.get(one.value.id)):
                                    map_fields.add(prop)
                                    note = param_notes[one.value.id]
                                    if map_value_is_collection(note, resolver):
                                        bad_fields.add(prop)
                                    field_notes.setdefault(prop, []).append(note)
                                field_notes.setdefault(prop, []).append(one.value)
                                touched.add(prop)
                            if isinstance(target, ast.Subscript):
                                field = None
                                if own_property(target.value):
                                    field = own_property(target.value)
                                elif isinstance(target.value, ast.Name) and target.value.id == 'self' and map_class:
                                    field = None
                                if field is not None or (map_class and isinstance(target.value, ast.Name)
                                                         and target.value.id == 'self'):
                                    if field is not None:
                                        map_fields.add(field)
                                        touched.add(field)
                                    key, value = target.slice, one.value
                                    if key_ok(key, params, locals_map, resolver) and not indexing_protocol(method):
                                        puts.append((field, key, value, method, one.lineno))
                            elif isinstance(target, ast.Attribute) and own_property(target):
                                touched.add(own_property(target))
                    elif isinstance(one, ast.AugAssign):
                        target = one.target
                        if isinstance(target, ast.Subscript):
                            field = own_property(target.value)
                            if field is None and map_class and isinstance(target.value, ast.Name) \
                                    and target.value.id == 'self':
                                field = None
                            if field is not None:
                                touched.add(field)
                        elif isinstance(target, ast.Attribute) and own_property(target):
                            touched.add(own_property(target))
                    elif isinstance(one, ast.Delete):
                        for target in one.targets:
                            if isinstance(target, ast.Subscript):
                                field = own_property(target.value)
                                if field is not None:
                                    touched.add(field)
                            elif isinstance(target, ast.Attribute) and own_property(target):
                                touched.add(own_property(target))
                    elif isinstance(one, ast.Call) and isinstance(one.func, ast.Attribute):
                        prop = own_property(one.func.value)
                        if prop:
                            if one.func.attr in ('get', 'setdefault', 'update', 'pop'):
                                map_fields.add(prop)
                            if one.func.attr == 'setdefault' and len(one.args) >= 2:
                                key, value = one.args[0], one.args[1]
                                if key_ok(key, params, locals_map, resolver) and not indexing_protocol(method):
                                    puts.append((prop, key, value, method, one.lineno))
                            if one.func.attr in ('setdefault', 'update', 'pop', 'popitem', 'clear'):
                                touched.add(prop)
                        elif map_class and isinstance(one.func.value, ast.Name) and one.func.value.id == 'self' \
                                and one.func.attr == 'setdefault' and len(one.args) >= 2:
                            if key_ok(one.args[0], params, locals_map, resolver) and not indexing_protocol(method):
                                puts.append((None, one.args[0], one.args[1], method, one.lineno))
                    elif isinstance(one, ast.Return) and one.value is not None:
                        for field in (map_fields | {None} if map_class else map_fields):
                            key = return_gives(one.value, field, params, locals_map, resolver)
                            if key is not None:
                                gives.append((field, method, one.lineno))
                mutated[method] = touched
            # A map that is not a field of a dict subclass is one of the class fields.
            puts = [one for one in puts if one[0] is None or (one[0] in map_fields and one[0] != '__dict__')]
            puts = [one for one in puts if one[0] is None or one[0] not in bad_fields]
            gives = [one for one in gives if one[0] is None or (one[0] in map_fields and one[0] != '__dict__')]
            gives = [one for one in gives if one[0] is None or not (mutated.get(one[1], set()) & map_fields)]
            if map_class:
                if not gives and puts:
                    gives.append((None, None, node.lineno))
            for field, key, value, put_method, _ in puts:
                params = set(method_parameters(put_method))
                param_notes = {arg.arg: arg.annotation for arg in
                               put_method.args.posonlyargs + put_method.args.args + put_method.args.kwonlyargs}
                locals_map = local_assignments(put_method)
                method_nodes = list(nodes_of(put_method.body))
                candidates = self.field_candidates(field, reader, full, field_notes, resolver) if field is not None else []
                declared = []
                if field is not None:
                    for note in field_notes.get(field, []):
                        found = map_value_annotation(note, resolver)
                        if found:
                            declared.append(found)
                if field is not None:
                    # the value annotation of the map itself may prove the kept thing
                    info = reader.class_fields.get(full, {}).get(field)
                    if info and info[2] and info[1] and field not in bad_fields:
                        candidates.append(info[1])
                structural, names = self.value_ok(value, params, locals_map, method_nodes, param_notes,
                                                  candidates, resolver, class_names, declared=declared)
                if not (structural or names):
                    continue
                for give_field, give_method, line in gives:
                    if give_field != field or give_method is put_method:
                        continue
                    self.found.append((full, rel, line, {full}, structural, names))

    def read_module(self, tree, module, rel, resolver):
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
                    if isinstance(target, ast.Name) and (
                            isinstance(node.value, ast.Dict)
                            or (isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name)
                                and node.value.func.id == 'dict')):
                        dicts.add(target.id)
                        dict_notes.setdefault(target.id, []).append(node.value)
        if not dicts:
            return
        functions = []

        def collect(body, ancestors):
            for node in body:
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

        collect(tree.body, [])
        decorator_names = set()
        for node in module_nodes(tree.body):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                for decorator in node.decorator_list:
                    target = decorator.func if isinstance(decorator, ast.Call) else decorator
                    name = last_name(target)
                    if name:
                        decorator_names.add(name)
        puts = []
        gives = []
        for function, ancestors in functions:
            scope = ancestors + [function]
            annotations = {}
            for one in scope:
                annotations.update(param_annotations(one))
            params = set(annotations)
            own_params = set(param_annotations(function))
            nodes = list(nodes_of(function.body))
            locals_map = local_assignments_in(nodes)
            touched = set()
            local_gives = []
            for one in nodes:
                if isinstance(one, ast.Assign):
                    for target in one.targets:
                        if isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name) \
                                and target.value.id in dicts:
                            key, value = target.slice, one.value
                            if key_ok(key, params, locals_map, resolver):
                                outer = scope[0]
                                decorator = len(scope) > 1 and returns_named_function(outer, function.name)
                                puts.append((target.value.id, key, value, outer, one.lineno,
                                             annotations, decorator, function, locals_map))
                        if target_name(target) in dicts:
                            touched.add(target_name(target))
                elif isinstance(one, (ast.AnnAssign, ast.AugAssign)):
                    if target_name(one.target) in dicts:
                        touched.add(target_name(one.target))
                elif isinstance(one, ast.Delete):
                    for target in one.targets:
                        if target_name(target) in dicts:
                            touched.add(target_name(target))
                elif isinstance(one, ast.Call) and isinstance(one.func, ast.Attribute):
                    if one.func.attr == 'setdefault' and isinstance(one.func.value, ast.Name) \
                            and one.func.value.id in dicts and len(one.args) >= 2:
                        if key_ok(one.args[0], params, locals_map, resolver):
                            outer = scope[0]
                            decorator = len(scope) > 1 and returns_named_function(outer, function.name)
                            puts.append((one.func.value.id, one.args[0], one.args[1], outer, one.lineno,
                                         annotations, decorator, function, locals_map))
                    if one.func.attr in ('setdefault', 'update', 'pop', 'popitem', 'clear'):
                        if target_name(one.func.value) in dicts:
                            touched.add(target_name(one.func.value))
                elif isinstance(one, ast.Return) and one.value is not None:
                    # module-level maps are written through their own names, not self
                    value = one.value
                    if isinstance(value, ast.Subscript) and isinstance(value.value, ast.Name) \
                            and value.value.id in dicts:
                        if key_ok(value.slice, own_params, locals_map, resolver):
                            local_gives.append((value.value.id, value.slice, function, one.lineno))
                    elif (isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute)
                          and value.func.attr == 'get' and isinstance(value.func.value, ast.Name)
                          and value.func.value.id in dicts and value.args):
                        if len(value.args) == 1 or (len(value.args) == 2 and isinstance(value.args[1], ast.Constant)
                                                    and value.args[1].value is None):
                            if key_ok(value.args[0], own_params, locals_map, resolver):
                                local_gives.append((value.func.value.id, value.args[0], function, one.lineno))
            if not (touched & dicts):
                gives.extend(local_gives)
        for dict_name, key, value, put_func, _, annotations, decorator, function, locals_map in puts:
            candidates = []
            for note in dict_notes.get(dict_name, []):
                found = map_value_annotation(note, resolver)
                if found:
                    candidates.append(found)
            params = set(param_annotations(function))
            method_nodes = list(nodes_of(function.body))
            structural, names = self.value_ok(value, params, locals_map, method_nodes, annotations, candidates,
                                              resolver, set(), declared=candidates)
            if not (structural or names):
                if decorator or put_func.name in decorator_names:
                    names = {'types.FunctionType'}
                else:
                    continue
            if not any(self.type_candidates([one]) for one in sorted(names)):
                continue
            for give_dict, give_key, give_func, line in gives:
                if give_dict != dict_name or give_func is put_func:
                    continue
                parts = {module + '.' + put_func.name if module else put_func.name,
                         module + '.' + give_func.name if module else give_func.name}
                name = module + '.' + dict_name if module else dict_name
                handed = structural or decorator or put_func.name in decorator_names
                self.found.append((name, rel, line, parts, handed, names))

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
