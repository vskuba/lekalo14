"""Observer: a class keeps a list of objects or functions, a method puts a parameter into it, a method walks it and calls each one."""
import ast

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
    """The field a method fills through this receiver: a list, or a list under a key of a map."""
    if isinstance(receiver, ast.Attribute):
        prop = own_property(receiver)
        if prop:
            return prop, 'list'
    if isinstance(receiver, ast.Subscript):
        prop = own_property(receiver.value)
        if prop:
            return prop, 'map'
    if isinstance(receiver, ast.Call) and isinstance(receiver.func, ast.Attribute):
        prop = own_property(receiver.func.value)
        if prop and receiver.func.attr in ('setdefault', 'get'):
            return prop, 'map'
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


def container_fields(node):
    """The fields the class's own indexing and iteration hand out: its elements, not its listeners."""
    found = set()
    for child in node.body:
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and child.name in (
                '__iter__', '__getitem__', '__len__', '__contains__', '__next__'):
            for one in own_nodes(child):
                prop = own_property(one)
                if prop:
                    found.add(prop)
    return found


def stops_early(body):
    return any(isinstance(one, (ast.Return, ast.Break, ast.Yield, ast.YieldFrom))
               for one in nodes_of(body))


def calls_of(body, target):
    """Lines where the loop variable is called as a statement whose answer nobody uses."""
    found = []
    for node in nodes_of(body):
        if not isinstance(node, ast.Expr):
            continue
        value = node.value
        if isinstance(value, ast.Await):
            value = value.value
        if not isinstance(value, ast.Call):
            continue
        func = value.func
        if isinstance(func, ast.Name) and func.id == target:
            found.append((value, None))
        elif isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id == target:
            found.append((value, func.attr))
    return found


def refers_to_element(expr, name, derived):
    """Whether an expression reads the loop element itself, or a local made from it."""
    for one in ast.walk(expr):
        if isinstance(one, ast.Name) and (one.id == name or one.id in derived):
            return True
    return False


def element_derived(body, name):
    """Locals of a loop body whose value is computed from the element itself."""
    derived = set()
    changed = True
    while changed:
        changed = False
        for one in nodes_of(body):
            if isinstance(one, ast.Assign):
                targets, value = one.targets, one.value
            elif isinstance(one, ast.AnnAssign):
                targets, value = [one.target], one.value
            else:
                continue
            if value is None or not refers_to_element(value, name, derived):
                continue
            for target in targets:
                names = [target] if isinstance(target, ast.Name) else \
                    list(target.elts) if isinstance(target, (ast.Tuple, ast.List)) else []
                for one_name in names:
                    if isinstance(one_name, ast.Name) and one_name.id not in derived:
                        derived.add(one_name.id)
                        changed = True
    return derived


def made_from_element(call, name, derived):
    """Whether what the call says is computed from the element it is told to."""
    given = list(call.args) + [one.value for one in call.keywords]
    return any(refers_to_element(one, name, derived) for one in given)


def inner_list_loops(body, listvar):
    """Loops in a body that walk a list kept as the value of a map entry."""
    found = []
    for node in nodes_of(body):
        if not isinstance(node, (ast.For, ast.AsyncFor)) or not isinstance(node.target, ast.Name):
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


class Sign:
    """The Observer sign of Python."""

    def __init__(self):
        self.found = []  # (class, file, line, item type, called method, enclosing method)

    def read(self, reader, tree, module, rel, resolver):
        for node, full in reader.classes:
            fields = set(reader.class_fields.get(full, {}))
            methods = [one for one in node.body if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))]
            potential = False
            for info in reader.class_fields.get(full, {}).values():
                if info[2] and info[1] and (function_type(info[1]) or not plain_data(info[1])):
                    potential = True
            for child in node.body:
                if isinstance(child, ast.AnnAssign) and isinstance(child.target, ast.Name):
                    if list_head(child.annotation) or map_of_lists_annotation(child.annotation):
                        potential = True
                elif isinstance(child, ast.Assign):
                    for target in child.targets:
                        if isinstance(target, ast.Name) and isinstance(child.value, (ast.List, ast.Dict, ast.Set, ast.Tuple)):
                            potential = True
                        elif isinstance(target, ast.Name) and isinstance(child.value, ast.Call) \
                                and isinstance(child.value.func, ast.Name) \
                                and child.value.func.id in ('list', 'dict', 'set', 'tuple'):
                            potential = True
            for method in methods:
                for arg in method.args.posonlyargs + method.args.args + method.args.kwonlyargs:
                    if list_head(arg.annotation) or map_of_lists_annotation(arg.annotation):
                        potential = True
                for child in method.body:
                    if isinstance(child, ast.AnnAssign) and own_property(child.target):
                        if list_head(child.annotation) or map_of_lists_annotation(child.annotation):
                            potential = True
                    elif isinstance(child, ast.Assign):
                        for target in child.targets:
                            if own_property(target) and isinstance(child.value, (ast.List, ast.Dict, ast.Set, ast.Tuple)):
                                potential = True
                            elif own_property(target) and isinstance(child.value, ast.Call) \
                                    and isinstance(child.value.func, ast.Name) \
                                    and child.value.func.id in ('list', 'dict', 'set', 'tuple'):
                                potential = True
            if not potential:
                continue
            method_nodes = [list(own_nodes(method)) for method in methods]
            puts = []
            for method, nodes in zip(methods, method_nodes):
                params = set(method_parameters(method))
                aliases = {}
                for one in nodes:
                    if isinstance(one, ast.Assign) and len(one.targets) == 1 and isinstance(one.targets[0], ast.Name):
                        value = one.value
                        own = None
                        if isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute) \
                                and value.func.attr in ('get', 'setdefault'):
                            own = own_property(value.func.value)
                        elif isinstance(value, ast.Subscript):
                            own = own_property(value.value)
                        elif isinstance(value, ast.Attribute):
                            own = own_property(value)
                        if own in fields:
                            aliases[one.targets[0].id] = (own, isinstance(value, (ast.Call, ast.Subscript)))
                for one in nodes:
                    if isinstance(one, ast.Call):
                        given = list(one.args) + [kw.value for kw in one.keywords]
                        field_args = [own_property(arg) for arg in given
                                      if isinstance(arg, ast.Attribute) and own_property(arg) in fields]
                        param_args = [arg.id for arg in given if isinstance(arg, ast.Name) and arg.id in params]
                        for field in field_args:
                            if param_args:
                                puts.append((field, param_args[0], False, one.lineno, method))
                    if isinstance(one, ast.Call) and isinstance(one.func, ast.Attribute) and one.args:
                        if one.func.attr in ('append', 'add', 'insert'):
                            value = one.args[-1] if one.func.attr == 'insert' else one.args[0]
                            if isinstance(value, ast.Name) and value.id in params:
                                if isinstance(one.func.value, ast.Name) and one.func.value.id in aliases:
                                    field, is_map = aliases[one.func.value.id]
                                    puts.append((field, value.id, is_map, one.lineno, method))
                                else:
                                    field, form = put_target(one.func.value, fields)
                                    if field:
                                        puts.append((field, value.id, form == 'map', one.lineno, method))
                    elif isinstance(one, ast.Assign):
                        for target in one.targets:
                            if isinstance(target, ast.Subscript) and own_property(target.value):
                                prop = own_property(target.value)
                                if isinstance(one.value, (ast.List, ast.Set, ast.Tuple)):
                                    for value in one.value.elts:
                                        if isinstance(value, ast.Name) and value.id in params:
                                            puts.append((prop, value.id, True, one.lineno, method))
                    elif isinstance(one, ast.AugAssign) and isinstance(one.op, ast.Add):
                        if isinstance(one.target, ast.Attribute) and own_property(one.target):
                            prop = own_property(one.target)
                            if isinstance(one.value, (ast.List, ast.Set, ast.Tuple)):
                                for value in one.value.elts:
                                    if isinstance(value, ast.Name) and value.id in params:
                                        puts.append((prop, value.id, False, one.lineno, method))
            if not puts:
                continue
            put_fields = {field for field, _, _, _, _ in puts}
            for field in put_fields:
                fields.add(field)
            map_fields = {field for field, _, is_map, _, _ in puts if is_map}
            annotations = {}
            for child in node.body:
                if isinstance(child, ast.AnnAssign):
                    prop = child.target.id if isinstance(child.target, ast.Name) else own_property(child.target)
                    if prop in fields:
                        annotations.setdefault(prop, []).append(child.annotation)
                elif isinstance(child, ast.Assign):
                    for target in child.targets:
                        if isinstance(target, ast.Attribute) and own_property(target) in fields:
                            annotations.setdefault(own_property(target), []).append(child.value)
            for nodes in method_nodes:
                for child in nodes:
                    if isinstance(child, ast.AnnAssign):
                        prop = child.target.id if isinstance(child.target, ast.Name) else own_property(child.target)
                        if prop in fields:
                            annotations.setdefault(prop, []).append(child.annotation)
                    elif isinstance(child, ast.Assign):
                        for target in child.targets:
                            if isinstance(target, ast.Attribute) and own_property(target) in fields:
                                annotations.setdefault(own_property(target), []).append(child.value)
            for field, notes in annotations.items():
                if any(map_of_lists_annotation(one) for one in notes):
                    map_fields.add(field)
            item_types = {}
            plain_fields = set()
            for field, param, _, _, method in puts:
                candidates = []
                info = reader.class_fields.get(full, {}).get(field)
                if info and info[2] and info[1]:
                    candidates.append(info[1])
                for note in annotations.get(field, []):
                    found = annotation_item(note, resolver)
                    if found:
                        candidates.append(found)
                for arg in method.args.posonlyargs + method.args.args + method.args.kwonlyargs:
                    if arg.arg == param:
                        found = annotation_item(arg.annotation, resolver)
                        if found:
                            candidates.append(found)
                kept = None
                for candidate in candidates:
                    if candidate and not plain_data(candidate) or function_type(candidate):
                        kept = candidate
                        break
                if kept:
                    item_types.setdefault(field, kept)
                elif candidates:
                    plain_fields.add(field)
            elements = container_fields(node)
            self_called_adds = set()
            for method, nodes in zip(methods, method_nodes):
                for one in nodes:
                    if isinstance(one, ast.Call) and isinstance(one.func, ast.Attribute):
                        if isinstance(one.func.value, ast.Name) and one.func.value.id == 'self' and one.func.attr in {
                                add_method.name for _, _, _, _, add_method in puts}:
                            self_called_adds.add(one.func.attr)
            for method, nodes in zip(methods, method_nodes):
                for loop in (one for one in nodes if isinstance(one, (ast.For, ast.AsyncFor))):
                    field, form = loop_field(loop.iter, fields)
                    if field is None or field not in put_fields:
                        continue
                    if field in elements:
                        continue  # the class hands this list out as its own elements; a collection is not a subject
                    if field_cleared_before(nodes, field, loop.lineno) and any(
                            add_method.name in self_called_adds for f, _, _, _, add_method in puts if f == field):
                        continue
                    if field in map_fields and form == 'list':
                        continue
                    if field in plain_fields:
                        continue
                    item_type = item_types.get(field)
                    if item_type is not None and not function_type(item_type) and plain_data(item_type):
                        continue
                    targets = []
                    if form == 'list':
                        if isinstance(loop.target, ast.Name):
                            targets.append((loop.body, loop.target.id))
                    elif form == 'map':
                        if isinstance(loop.target, ast.Name):
                            targets.append((loop.body, loop.target.id))
                    elif form in ('values', 'items'):
                        if stops_early(loop.body):
                            continue
                        if form == 'values':
                            listvar = loop.target.id if isinstance(loop.target, ast.Name) else None
                        else:
                            listvar = (loop.target.elts[1].id if isinstance(loop.target, ast.Tuple)
                                       and len(loop.target.elts) == 2 and isinstance(loop.target.elts[1], ast.Name)
                                       else None)
                        if listvar is None:
                            continue
                        for inner in inner_list_loops(loop.body, listvar):
                            if isinstance(inner.target, ast.Name):
                                targets.append((inner.body, inner.target.id))
                    for body, name in targets:
                        if stops_early(body):
                            continue
                        derived = element_derived(body, name)
                        for call, method_name in calls_of(body, name):
                            if not call.args and not call.keywords and method_name is not None:
                                continue  # a bare method call on each kept thing is a worker, not a notification
                            if made_from_element(call, name, derived):
                                continue  # each is told news computed from itself: layout or a query, not an observer
                            self.found.append((full, rel, call.lineno, item_type, method_name, method.name))

    def join(self, records, types):
        for full, rel, line, item_type, called, owner in self.found:
            if full not in types.all:
                continue
            if called is not None and called == owner:
                continue  # forwarding its own method to a list is a composite or a chain, not an observer
            parts = {full}
            if item_type in types.all:
                heirs = types.below(item_type)
                if heirs or types.all[item_type]['kind'] in ('interface', 'abstract'):
                    parts |= set(heirs)
            add(types.all[full], 'observer', full, rel, line, parts)
