"""Registry: a class or a module keeps objects under a key; one method puts a parameter in, another gives it back."""
import ast

from ...sign_groups import add
from ...signs_py import (annotation_info, function_type, last_name, method_parameters, nodes_of,
                         own_property, parsed_annotation, plain_data)


def map_head(node):
    return last_name(node) in ('dict', 'Dict', 'Mapping', 'MutableMapping', 'DefaultDict', 'OrderedDict', 'ChainMap')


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


def type_candidates(candidates):
    for one in candidates:
        if one and function_type(one):
            return one
    for one in candidates:
        if one and not plain_data(one):
            return one
    return None


def target_name(target):
    """The map or field a target writes to."""
    node = target
    while isinstance(node, (ast.Subscript, ast.Attribute)):
        prop = own_property(node)
        if prop:
            return prop
        node = node.value
    return node.id if isinstance(node, ast.Name) else None


def writes_to(nodes, names):
    """Whether a body stores into or mutates one of the named maps."""
    for node in nodes:
        targets = []
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
            targets = [node.target]
        elif isinstance(node, ast.Delete):
            targets = node.targets
        for target in targets:
            if target_name(target) in names:
                return True
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in ('setdefault', 'update', 'pop', 'popitem', 'clear'):
                if target_name(node.func.value) in names:
                    return True
    return False


def returns_named_function(outer, name):
    """Whether an outer function gives back its nested function of this name."""
    for one in nodes_of(outer.body):
        if isinstance(one, ast.Return) and isinstance(one.value, ast.Name) and one.value.id == name:
            return True
    return False


class Sign:
    """The Registry sign of Python."""

    def __init__(self):
        self.found = []  # (name, file, line, parts)

    def read(self, reader, tree, module, rel, resolver):
        self.read_classes(reader, tree, module, rel, resolver)
        self.read_module(tree, module, rel, resolver)

    def read_classes(self, reader, tree, module, rel, resolver):
        for node, full in reader.classes:
            methods = [one for one in node.body if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))]
            potential = False
            for child in node.body:
                if isinstance(child, ast.AnnAssign) and isinstance(child.target, ast.Name) \
                        and map_annotation(child.annotation):
                    potential = True
                elif isinstance(child, ast.Assign):
                    for target in child.targets:
                        if isinstance(target, ast.Name) and (
                                isinstance(child.value, ast.Dict) or (
                                    isinstance(child.value, ast.Call) and isinstance(child.value.func, ast.Name)
                                    and child.value.func.id == 'dict')):
                            potential = True
            for method in methods:
                for arg in method.args.posonlyargs + method.args.args + method.args.kwonlyargs:
                    if map_annotation(arg.annotation):
                        potential = True
                for child in method.body:
                    if isinstance(child, ast.AnnAssign) and own_property(child.target) \
                            and map_annotation(child.annotation):
                        potential = True
                    elif isinstance(child, ast.Assign):
                        for target in child.targets:
                            if own_property(target) and (
                                    isinstance(child.value, ast.Dict) or (
                                        isinstance(child.value, ast.Call) and isinstance(child.value.func, ast.Name)
                                        and child.value.func.id == 'dict')):
                                potential = True
            if not potential:
                continue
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
                arg_notes = {arg.arg: arg.annotation for arg in
                             method.args.posonlyargs + method.args.args + method.args.kwonlyargs}
                nodes = list(nodes_of(method.body))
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
                                if isinstance(one.value, ast.Name) and map_annotation(arg_notes.get(one.value.id)):
                                    map_fields.add(prop)
                                    note = arg_notes[one.value.id]
                                    if map_value_is_collection(note, resolver):
                                        bad_fields.add(prop)
                                    field_notes.setdefault(prop, []).append(note)
                                field_notes.setdefault(prop, []).append(one.value)
                            if isinstance(target, ast.Subscript) and own_property(target.value):
                                field = own_property(target.value)
                                touched.add(field)
                                if (isinstance(target.slice, ast.Name) and isinstance(one.value, ast.Name)):
                                    key, value = target.slice.id, one.value.id
                                    if key in params and value in params and key != value:
                                        puts.append((field, key, value, method, one.lineno))
                            elif isinstance(target, ast.Attribute) and own_property(target):
                                touched.add(own_property(target))
                    elif isinstance(one, ast.AugAssign):
                        target = one.target
                        if isinstance(target, ast.Subscript) and own_property(target.value):
                            touched.add(own_property(target.value))
                        elif isinstance(target, ast.Attribute) and own_property(target):
                            touched.add(own_property(target))
                    elif isinstance(one, ast.Delete):
                        for target in one.targets:
                            if isinstance(target, ast.Subscript) and own_property(target.value):
                                touched.add(own_property(target.value))
                            elif isinstance(target, ast.Attribute) and own_property(target):
                                touched.add(own_property(target))
                    elif isinstance(one, ast.Call) and isinstance(one.func, ast.Attribute):
                        prop = own_property(one.func.value)
                        if prop:
                            if one.func.attr in ('get', 'setdefault', 'update', 'pop'):
                                map_fields.add(prop)
                            if one.func.attr == 'setdefault' and len(one.args) >= 2:
                                if isinstance(one.args[0], ast.Name) and isinstance(one.args[1], ast.Name):
                                    key, value = one.args[0].id, one.args[1].id
                                    if key in params and value in params and key != value:
                                        puts.append((prop, key, value, method, one.lineno))
                            if one.func.attr in ('setdefault', 'update', 'pop', 'popitem', 'clear'):
                                touched.add(prop)
                    elif isinstance(one, ast.Return) and one.value is not None:
                        value = one.value
                        key = None
                        field = None
                        if (isinstance(value, ast.Subscript) and isinstance(value.value, ast.Attribute)
                                and own_property(value.value) and isinstance(value.slice, ast.Name)):
                            field, key = own_property(value.value), value.slice.id
                        elif (isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute)
                              and value.func.attr == 'get' and isinstance(value.func.value, ast.Attribute)
                              and own_property(value.func.value) and value.args
                              and isinstance(value.args[0], ast.Name)):
                            if len(value.args) == 1 or (len(value.args) == 2 and isinstance(value.args[1], ast.Constant)
                                                        and value.args[1].value is None):
                                field, key = own_property(value.func.value), value.args[0].id
                        if field and key in params:
                            gives.append((field, key, method, one.lineno))
                mutated[method] = touched
            puts = [one for one in puts if one[0] in map_fields and one[0] not in bad_fields]
            gives = [one for one in gives if one[0] in map_fields and not (mutated.get(one[2], set()) & map_fields)]
            for field, key, value, put_method, _ in puts:
                candidates = []
                info = reader.class_fields.get(full, {}).get(field)
                if info and info[2] and info[1] and field not in bad_fields:
                    candidates.append(info[1])
                for note in field_notes.get(field, []):
                    found = map_value_annotation(note, resolver)
                    if found:
                        candidates.append(found)
                for arg in put_method.args.posonlyargs + put_method.args.args + put_method.args.kwonlyargs:
                    if arg.arg == value:
                        base, item, collection = annotation_info(arg.annotation, resolver)
                        if not collection:
                            candidates.append(base or item)
                kept = type_candidates(candidates)
                if kept is None:
                    continue
                for give_field, give_key, give_method, line in gives:
                    if give_field != field or give_method is put_method:
                        continue
                    self.found.append((full, rel, line, {full}))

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
        for node in ast.walk(tree):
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
            touched = set()
            local_gives = []
            for one in nodes:
                if isinstance(one, ast.Assign):
                    for target in one.targets:
                        if isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name) \
                                and target.value.id in dicts and isinstance(target.slice, ast.Name) \
                                and isinstance(one.value, ast.Name):
                            key, value = target.slice.id, one.value.id
                            if key in params and value in params and key != value:
                                outer = scope[0]
                                decorator = len(scope) > 1 and returns_named_function(outer, function.name)
                                puts.append((target.value.id, key, value, outer, one.lineno,
                                             annotations.get(value), decorator))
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
                        if isinstance(one.args[0], ast.Name) and isinstance(one.args[1], ast.Name):
                            key, value = one.args[0].id, one.args[1].id
                            if key in params and value in params and key != value:
                                outer = scope[0]
                                decorator = len(scope) > 1 and returns_named_function(outer, function.name)
                                puts.append((one.func.value.id, key, value, outer, one.lineno,
                                             annotations.get(value), decorator))
                    if one.func.attr in ('setdefault', 'update', 'pop', 'popitem', 'clear'):
                        if target_name(one.func.value) in dicts:
                            touched.add(target_name(one.func.value))
                elif isinstance(one, ast.Return) and one.value is not None:
                    value = one.value
                    key = None
                    if (isinstance(value, ast.Subscript) and isinstance(value.value, ast.Name)
                            and value.value.id in dicts and isinstance(value.slice, ast.Name)):
                        key = value.slice.id
                    elif (isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute)
                          and value.func.attr == 'get' and isinstance(value.func.value, ast.Name)
                          and value.func.value.id in dicts and value.args
                          and isinstance(value.args[0], ast.Name)):
                        if len(value.args) == 1 or (len(value.args) == 2 and isinstance(value.args[1], ast.Constant)
                                                    and value.args[1].value is None):
                            key = value.args[0].id
                    if key and key in own_params:
                        outer = ancestors[0] if ancestors else function
                        local_gives.append((value.value.id if isinstance(value, ast.Subscript) else value.func.value.id,
                                            key, outer, one.lineno))
            if not (touched & dicts):
                gives.extend(local_gives)
        for dict_name, key, value, put_func, _, value_annotation, decorator in puts:
            candidates = []
            for note in dict_notes.get(dict_name, []):
                found = map_value_annotation(note, resolver)
                if found:
                    candidates.append(found)
            base, item, collection = annotation_info(value_annotation, resolver) if value_annotation is not None else (None, None, False)
            if not collection:
                candidates.append(base or item)
            if decorator or put_func.name in decorator_names:
                candidates.append('types.FunctionType')
            kept = type_candidates(candidates)
            if kept is None:
                continue
            for give_dict, give_key, give_func, line in gives:
                if give_dict != dict_name or give_func is put_func:
                    continue
                parts = {module + '.' + put_func.name if module else put_func.name,
                         module + '.' + give_func.name if module else give_func.name}
                name = module + '.' + dict_name if module else dict_name
                self.found.append((name, rel, line, parts))

    def join(self, records, types):
        for name, rel, line, parts in self.found:
            home = types.all.get(name)
            if home is None:
                home = next((one for one in records if one['name'] == name), None)
            if home is None:
                owner = name.rsplit('.', 1)[0]
                home = next((one for one in records if one['name'] == owner), None)
            if home is None:
                continue
            add(home, 'registry', name, rel, line, parts)
