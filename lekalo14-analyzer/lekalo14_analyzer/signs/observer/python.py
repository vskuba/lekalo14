"""Observer: a class keeps callables in its own list, set or map, a public method puts a handed one in, another method walks it and calls each one itself."""
import ast
from dataclasses import dataclass

from ...sign_groups import add
from ...signs_py import (annotation_info, function_type, last_name, method_parameters, nodes_of,
                         own_nodes, own_property, parsed_annotation, plain_data)


def list_head(node):
    return last_name(node) in ('list', 'List', 'tuple', 'Tuple', 'set', 'Set', 'Sequence', 'Iterable', 'Collection',
                               'MutableSequence', 'Deque', 'deque')


def map_head(node):
    return last_name(node) in ('dict', 'Dict', 'Mapping', 'MutableMapping', 'DefaultDict', 'OrderedDict', 'ChainMap')


def map_of_lists_annotation(node):
    node = parsed_annotation(node)
    if node is None:
        return False
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return map_of_lists_annotation(node.left) or map_of_lists_annotation(node.right)
    if isinstance(node, ast.Subscript) and last_name(node.value) in ('Optional', 'Union', 'Annotated'):
        inner = node.slice
        return any(map_of_lists_annotation(one) for one in (inner.elts if isinstance(inner, ast.Tuple) else [inner]))
    if isinstance(node, ast.Subscript) and map_head(node.value):
        inner = node.slice
        elts = inner.elts if isinstance(inner, ast.Tuple) else [inner]
        if len(elts) >= 2:
            value = parsed_annotation(elts[1])
            return list_head(value) or (isinstance(value, ast.Subscript) and list_head(value.value))
    return False


def annotation_item(node, resolver, inside_map=False):
    """The class of the objects or functions kept in an annotation."""
    node = parsed_annotation(node)
    if node is None:
        return None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        for side in (node.left, node.right):
            found = annotation_item(side, resolver, inside_map)
            if found:
                return found
        return None
    if isinstance(node, ast.Subscript) and last_name(node.value) in ('Optional', 'Union', 'Annotated'):
        inner = node.slice
        for one in (inner.elts if isinstance(inner, ast.Tuple) else [inner]):
            found = annotation_item(one, resolver, inside_map)
            if found:
                return found
        return None
    if isinstance(node, ast.Subscript) and map_head(node.value):
        inner = node.slice
        elts = inner.elts if isinstance(inner, ast.Tuple) else [inner]
        if len(elts) >= 2:
            return annotation_item(elts[1], resolver, True)
        return None
    if isinstance(node, ast.Subscript) and list_head(node.value):
        inner = node.slice
        first = inner.elts[0] if isinstance(inner, ast.Tuple) else inner
        base, item, _ = annotation_info(first, resolver)
        if item or base:
            return item or base
        return annotation_item(first, resolver, inside_map)
    base, item, _ = annotation_info(node, resolver)
    if item or base:
        return item or base
    name = last_name(node) if isinstance(node, (ast.Name, ast.Attribute)) else None
    if name and (plain_data(name) or function_type(name) or list_head(node) or map_head(node)):
        return 'builtins.' + name
    return None


def put_target(receiver, fields):
    """The field a method fills through this receiver: the list itself, or a list under a map key."""
    if isinstance(receiver, ast.Attribute):
        prop = own_property(receiver)
        if prop:
            return prop, 'list'
    if isinstance(receiver, ast.Subscript):
        prop = own_property(receiver.value)
        if prop:
            return prop, 'map_list'
    if isinstance(receiver, ast.Call) and isinstance(receiver.func, ast.Attribute):
        prop = own_property(receiver.func.value)
        if prop and receiver.func.attr in ('setdefault', 'get'):
            return prop, 'map_list'
    return None, None


def loop_field(node, fields):
    """The field a for loop walks: the list itself, its values, its items, or one list under a key."""
    while isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in (
            'list', 'tuple', 'set', 'sorted', 'reversed') and node.args:
        node = node.args[0]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        prop = own_property(node.func.value)
        if prop in fields:
            if node.func.attr == 'values':
                return prop, 'values'
            if node.func.attr == 'items':
                return prop, 'items'
            if node.func.attr == 'get':
                return prop, 'map'
            if node.func.attr == 'copy':
                return prop, 'list'
    if isinstance(node, ast.Subscript):
        if isinstance(node.slice, ast.Slice):
            prop = own_property(node.value)
            if prop in fields:
                return prop, 'list'
            return None, None
        prop = own_property(node.value)
        if prop in fields:
            return prop, 'map'
    prop = own_property(node)
    if prop in fields:
        return prop, 'list'
    return None, None


def stops_early(body):
    return any(isinstance(one, (ast.Return, ast.Break, ast.Yield, ast.YieldFrom))
               for one in nodes_of(body))


def element_calls(body, names):
    """Statements that call one of the kept names itself; their answer nobody uses."""
    found = []
    for node in nodes_of(body):
        if not isinstance(node, ast.Expr):
            continue
        value = node.value
        if isinstance(value, ast.Await):
            value = value.value
        if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id in names:
            found.append(value)
    return found


def inner_list_loops(body, listvar):
    """Loops in a body that walk a list kept as the value of a map entry."""
    found = []
    for node in nodes_of(body):
        if not isinstance(node, (ast.For, ast.AsyncFor)) or not isinstance(node.target, (ast.Name, ast.Tuple)):
            continue
        node_iter = node.iter
        while isinstance(node_iter, ast.Call) and isinstance(node_iter.func, ast.Name) and node_iter.func.id in (
                'list', 'tuple', 'set', 'sorted', 'reversed') and node_iter.args:
            node_iter = node_iter.args[0]
        if isinstance(node_iter, ast.Name) and node_iter.id == listvar:
            found.append(node)
        elif (isinstance(node_iter, ast.Call) and isinstance(node_iter.func, ast.Attribute)
              and node_iter.func.attr == 'copy' and isinstance(node_iter.func.value, ast.Name)
              and node_iter.func.value.id == listvar):
            found.append(node)
    return found


def field_cleared_before(nodes, field, line):
    """The field is emptied in the same method before the loop that walks it."""
    for one in nodes:
        if getattr(one, 'lineno', line) >= line:
            continue
        if isinstance(one, ast.Assign):
            for target in one.targets:
                if own_property(target) != field:
                    continue
                value = one.value
                if isinstance(value, (ast.List, ast.Tuple, ast.Set)) and not value.elts:
                    return True
                if isinstance(value, ast.Dict) and not value.keys:
                    return True
        if isinstance(one, ast.Expr) and isinstance(one.value, ast.Call) and isinstance(one.value.func, ast.Attribute) \
                and own_property(one.value.func.value) == field and one.value.func.attr == 'clear':
            return True
    return False


def value_elements(value, params):
    """(handed parameter, tuple position) pairs a stored value carries; position None means the value itself."""
    if isinstance(value, ast.Name) and value.id in params:
        return [(value.id, None)]
    if isinstance(value, ast.Tuple):
        found = []
        for position, one in enumerate(value.elts):
            if isinstance(one, ast.Name) and one.id in params:
                found.append((one.id, position))
        return found
    return []


def target_names(target, slots):
    """Loop-target names that stand in the tuple positions of the handled callables."""
    names = set()
    if None in slots and isinstance(target, ast.Name):
        names.add(target.id)
    if isinstance(target, ast.Tuple):
        for position, one in enumerate(target.elts):
            if position in slots and isinstance(one, ast.Name):
                names.add(one.id)
    return names


def unpacked_names(body, item, slots):
    """Names unpacked from a loop item by an assignment in the loop body."""
    names = set()
    for node in nodes_of(body):
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.AnnAssign):
            targets, value = [node.target], node.value
        else:
            continue
        if value is None or not isinstance(value, ast.Name) or value.id != item:
            continue
        for target in targets:
            names |= target_names(target, slots)
    return names


def loop_names(loop, slots):
    """The names the loop target gives to the handled callables being walked."""
    names = target_names(loop.target, slots)
    if isinstance(loop.target, ast.Name) and any(one is not None for one in slots):
        names |= unpacked_names(loop.body, loop.target.id, slots)
    return names


def add_loop_calls(found, full, rel, loop, slots, item_type, owner):
    """Record direct calls of the callables the loop target takes from a stored tuple or list."""
    if stops_early(loop.body):
        return
    names = loop_names(loop, slots)
    if not names:
        return
    for call in element_calls(loop.body, names):
        found.append((full, rel, call.lineno, item_type, owner))


@dataclass
class ClassRead:
    """One class being read: its name, file, methods, their nodes and the resolver."""
    found: list
    reader: object
    node: ast.ClassDef
    full: str
    rel: str
    methods: list
    method_nodes: list
    resolver: object


@dataclass
class KeptFields:
    """The fields one class keeps callables in, with their kinds, item types and add methods."""
    fields: set
    put_fields: set
    plain_fields: set
    kinds: dict
    item_types: dict
    add_names: dict
    self_added: set


def method_args(method):
    """The positional, bare and keyword-only parameters of a method."""
    return method.args.posonlyargs + method.args.args + method.args.kwonlyargs


def container_annotation(annotation):
    """Whether an annotation names a list or a map of lists."""
    return list_head(annotation) or map_of_lists_annotation(annotation)


def container_value(value):
    """Whether an assigned value is a list, dict, set, tuple or one of their constructors."""
    return isinstance(value, (ast.List, ast.Dict, ast.Set, ast.Tuple)) or (
        isinstance(value, ast.Call) and isinstance(value.func, ast.Name)
        and value.func.id in ('list', 'dict', 'set', 'tuple'))


def keeps_containers_in_fields(reader, full):
    """Whether a recorded class field holds functions or is a collection of them."""
    for info in reader.class_fields.get(full, {}).values():
        if info[2] and info[1] and (function_type(info[1]) or not plain_data(info[1])):
            return True
    return False


def class_body_keeps_containers(node):
    """Whether a class-level annotation or assignment declares a list or map field."""
    for child in node.body:
        if isinstance(child, ast.AnnAssign) and isinstance(child.target, ast.Name):
            if container_annotation(child.annotation):
                return True
        elif isinstance(child, ast.Assign):
            for target in child.targets:
                if isinstance(target, ast.Name) and container_value(child.value):
                    return True
    return False


def method_body_keeps_containers(body):
    """Whether a method body annotates or assigns an own field with a list or map."""
    for child in body:
        if isinstance(child, ast.AnnAssign) and own_property(child.target):
            if container_annotation(child.annotation):
                return True
        elif isinstance(child, ast.Assign):
            for target in child.targets:
                if own_property(target) and container_value(child.value):
                    return True
    return False


def method_keeps_containers(method):
    """Whether a method parameter or an own-field statement holds a list or map."""
    return any(container_annotation(arg.annotation) for arg in method_args(method)) or method_body_keeps_containers(method.body)


def class_has_potential(reading):
    """Whether the class can keep callables in a list or a map of lists."""
    if keeps_containers_in_fields(reading.reader, reading.full):
        return True
    if class_body_keeps_containers(reading.node):
        return True
    return any(method_keeps_containers(one) for one in reading.methods)


def field_aliases(nodes, fields):
    """Local aliases of kept fields, with whether they were read through a call or a subscript."""
    aliases = {}
    for one in nodes:
        if not (isinstance(one, ast.Assign) and len(one.targets) == 1 and isinstance(one.targets[0], ast.Name)):
            continue
        value = one.value
        own = None
        if isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute) and value.func.attr in ('get', 'setdefault'):
            own = own_property(value.func.value)
        elif isinstance(value, ast.Subscript):
            own = own_property(value.value)
        elif isinstance(value, ast.Attribute):
            own = own_property(value)
        if own in fields:
            aliases[one.targets[0].id] = (own, isinstance(value, (ast.Call, ast.Subscript)))
    return aliases


def call_field_puts(one, method, params, fields):
    """Puts a handed parameter into a field the call receives."""
    given = list(one.args) + [kw.value for kw in one.keywords]
    field_args = [own_property(arg) for arg in given
                  if isinstance(arg, ast.Attribute) and own_property(arg) in fields]
    param_args = [arg.id for arg in given if isinstance(arg, ast.Name) and arg.id in params]
    found = []
    for field in field_args:
        if param_args:
            found.append((field, param_args[0], 'list', None, one.lineno, method))
    return found


def alias_target(receiver, aliases, fields):
    """The field and container a call adds to, directly or through an alias."""
    if isinstance(receiver, ast.Name) and receiver.id in aliases:
        field, is_map = aliases[receiver.id]
        return field, ('map_list' if is_map else 'list')
    return put_target(receiver, fields)


def call_append_puts(one, method, params, aliases, fields):
    """Puts a value added by append, add or insert into a kept field."""
    if not (isinstance(one.func, ast.Attribute) and one.args and one.func.attr in ('append', 'add', 'insert')):
        return []
    value = one.args[-1] if one.func.attr == 'insert' else one.args[0]
    field, container = alias_target(one.func.value, aliases, fields)
    if not field:
        return []
    return [(field, param, container, slot, one.lineno, method)
            for param, slot in value_elements(value, params)]


def assign_puts(one, method, params):
    """Puts assigned to a field subscript: a parameter or a list of handed parameters."""
    found = []
    for target in one.targets:
        if not (isinstance(target, ast.Subscript) and own_property(target.value)):
            continue
        prop = own_property(target.value)
        if isinstance(one.value, ast.Name) and one.value.id in params:
            found.append((prop, one.value.id, 'map_value', None, one.lineno, method))
        elif isinstance(one.value, (ast.List, ast.Set, ast.Tuple)):
            for value in one.value.elts:
                for param, slot in value_elements(value, params):
                    found.append((prop, param, 'map_list', slot, one.lineno, method))
    return found


def augassign_puts(one, method, params):
    """Puts a handed parameter added to a kept field by an augmented assignment."""
    if not isinstance(one.op, ast.Add):
        return []
    if not (isinstance(one.target, ast.Attribute) and own_property(one.target)):
        return []
    if not isinstance(one.value, (ast.List, ast.Set, ast.Tuple)):
        return []
    prop = own_property(one.target)
    return [(prop, param, 'list', slot, one.lineno, method)
            for value in one.value.elts for param, slot in value_elements(value, params)]


def collect_puts(reading, fields):
    """The places where public methods put handed callables into kept fields."""
    puts = []
    for method, nodes in zip(reading.methods, reading.method_nodes):
        if method.name.startswith('_'):
            continue
        params = set(method_parameters(method))
        aliases = field_aliases(nodes, fields)
        for one in nodes:
            if isinstance(one, ast.Call):
                puts += call_field_puts(one, method, params, fields)
                puts += call_append_puts(one, method, params, aliases, fields)
            elif isinstance(one, ast.Assign):
                puts += assign_puts(one, method, params)
            elif isinstance(one, ast.AugAssign):
                puts += augassign_puts(one, method, params)
    return puts


def put_kinds(puts):
    """The container form and tuple position of every put, by field."""
    kinds = {}
    for field, param, container, slot, line, method in puts:
        kinds.setdefault(field, set()).add((container, slot))
    return kinds


def put_add_names(puts):
    """The add methods that put into each field."""
    names = {}
    for field, param, container, slot, line, method in puts:
        names.setdefault(field, set()).add(method.name)
    return names


def self_called_adds(reading, puts):
    """Add methods of the puts that any method calls on self."""
    wanted = {method.name for _, _, _, _, _, method in puts}
    found = set()
    for nodes in reading.method_nodes:
        for one in nodes:
            if isinstance(one, ast.Call) and isinstance(one.func, ast.Attribute):
                if isinstance(one.func.value, ast.Name) and one.func.value.id == 'self' and one.func.attr in wanted:
                    found.add(one.func.attr)
    return found


def annotation_entries(statements, fields):
    """Field notes from annotated names or assignments to kept fields."""
    notes = {}
    for child in statements:
        if isinstance(child, ast.AnnAssign):
            prop = child.target.id if isinstance(child.target, ast.Name) else own_property(child.target)
            if prop in fields:
                notes.setdefault(prop, []).append(child.annotation)
        elif isinstance(child, ast.Assign):
            for target in child.targets:
                if isinstance(target, ast.Attribute) and own_property(target) in fields:
                    notes.setdefault(own_property(target), []).append(child.value)
    return notes


def class_annotations(reading, fields):
    """Field notes from the class body and every method, in source order."""
    notes = annotation_entries(reading.node.body, fields)
    for nodes in reading.method_nodes:
        for prop, rows in annotation_entries(nodes, fields).items():
            notes.setdefault(prop, []).extend(rows)
    return notes


def item_type_candidates(reading, field, param, method, annotations):
    """The types that may describe the callables a put hands to a field."""
    candidates = []
    info = reading.reader.class_fields.get(reading.full, {}).get(field)
    if info and info[2] and info[1]:
        candidates.append(info[1])
    for note in annotations.get(field, []):
        found = annotation_item(note, reading.resolver)
        if found:
            candidates.append(found)
    for arg in method_args(method):
        if arg.arg == param:
            found = annotation_item(arg.annotation, reading.resolver)
            if found:
                candidates.append(found)
    return candidates


def put_item_types(reading, puts, annotations):
    """The type of the callables kept in each field, and the fields that keep plain data."""
    item_types = {}
    plain_fields = set()
    for field, param, container, slot, line, method in puts:
        candidates = item_type_candidates(reading, field, param, method, annotations)
        kept = None
        for candidate in candidates:
            if candidate and not plain_data(candidate) or function_type(candidate):
                kept = candidate
                break
        if kept:
            item_types.setdefault(field, kept)
        elif candidates:
            plain_fields.add(field)
    return item_types, plain_fields


def slots_of(kinds, field, container):
    """Tuple positions kept under one container form of a field."""
    return {slot for kind, slot in kinds.get(field, set()) if kind == container}


def loop_skipped(nodes, loop, field, kept):
    """Whether a loop over a kept field cannot be an observer walk."""
    if field is None or field not in kept.put_fields or field in kept.plain_fields:
        return True
    if field_cleared_before(nodes, field, loop.lineno) and kept.add_names.get(field, set()) & kept.self_added:
        return True
    item_type = kept.item_types.get(field)
    return item_type is not None and not function_type(item_type) and plain_data(item_type)


def value_loop_target(loop, form):
    """The loop target that takes one map value, and the list name it may hold."""
    if form == 'values':
        return loop.target, loop.target.id if isinstance(loop.target, ast.Name) else None
    target = loop.target
    value_target = target.elts[1] if isinstance(target, ast.Tuple) and len(target.elts) == 2 else None
    listvar = value_target.id if isinstance(value_target, ast.Name) else None
    return value_target, listvar


def record_value_walk(reading, kept, loop, field, form, method):
    """Record calls of callables kept as map values, or inside lists under map keys."""
    if stops_early(loop.body):
        return
    field_kinds = kept.kinds.get(field, set())
    list_slots = {slot for container, slot in field_kinds if container == 'map_list'}
    value_slots = {slot for container, slot in field_kinds if container == 'map_value'}
    value_target, listvar = value_loop_target(loop, form)
    if list_slots and listvar is not None:
        for inner in inner_list_loops(loop.body, listvar):
            add_loop_calls(reading.found, reading.full, reading.rel, inner, list_slots,
                           kept.item_types.get(field), method.name)
    if value_slots:
        direct_names = target_names(value_target, value_slots) if value_target is not None else set()
        if direct_names:
            for call in element_calls(loop.body, direct_names):
                reading.found.append((reading.full, reading.rel, call.lineno,
                                      kept.item_types.get(field), method.name))


def record_loop(reading, kept, loop, field, form, method):
    """Record the calls of the callables one loop walks out of a kept field."""
    item_type = kept.item_types.get(field)
    if form == 'list':
        add_loop_calls(reading.found, reading.full, reading.rel, loop,
                       slots_of(kept.kinds, field, 'list'), item_type, method.name)
    elif form == 'map':
        add_loop_calls(reading.found, reading.full, reading.rel, loop,
                       slots_of(kept.kinds, field, 'map_list'), item_type, method.name)
    elif form in ('values', 'items'):
        record_value_walk(reading, kept, loop, field, form, method)


def record_class_loops(reading, kept):
    """Walk every method loop and record calls of the callables it takes from kept fields."""
    for method, nodes in zip(reading.methods, reading.method_nodes):
        for loop in (one for one in nodes if isinstance(one, (ast.For, ast.AsyncFor))):
            field, form = loop_field(loop.iter, kept.fields)
            if loop_skipped(nodes, loop, field, kept):
                continue
            record_loop(reading, kept, loop, field, form, method)


def read_class_loops(reading, fields, puts):
    """Read the kept fields of one class and the loops that call what they keep."""
    for field, *_ in puts:
        fields.add(field)
    kept = KeptFields(
        fields=fields,
        put_fields={field for field, *_ in puts},
        plain_fields=set(),
        kinds=put_kinds(puts),
        item_types={},
        add_names=put_add_names(puts),
        self_added=self_called_adds(reading, puts),
    )
    annotations = class_annotations(reading, fields)
    for field, notes in annotations.items():
        if any(map_of_lists_annotation(one) for one in notes) and field in kept.kinds:
            kept.kinds[field] = {('map_list', slot) if container == 'list' else (container, slot)
                                 for container, slot in kept.kinds[field]}
    kept.item_types, kept.plain_fields = put_item_types(reading, puts, annotations)
    record_class_loops(reading, kept)


class Sign:
    """The Observer sign of Python."""

    def __init__(self):
        self.found = []  # (class, file, line, item type, enclosing method)

    def read(self, reader, tree, module, rel, resolver):
        """Read each class for a kept list or map of callables filled by one public method and walked by another."""
        for node, full in reader.classes:
            methods = [one for one in node.body if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))]
            method_nodes = [list(own_nodes(method)) for method in methods]
            reading = ClassRead(self.found, reader, node, full, rel, methods, method_nodes, resolver)
            if not class_has_potential(reading):
                continue
            fields = set(reader.class_fields.get(full, {}))
            puts = collect_puts(reading, fields)
            if not puts:
                continue
            read_class_loops(reading, fields, puts)

    def join(self, records, types):
        for full, rel, line, item_type, owner in self.found:
            if full not in types.all:
                continue
            parts = {full}
            if item_type in types.all:
                heirs = types.below(item_type)
                if heirs or types.all[item_type]['kind'] in ('interface', 'abstract'):
                    parts |= set(heirs)
            add(types.all[full], 'observer', full, rel, line, parts)


SIGN = Sign
