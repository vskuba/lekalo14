"""Lazy Load: a method checks its own field, makes an object only when empty, keeps it there and returns it;
with a full field the method gives the same field, it never raises."""
import ast

from ...sign_groups import add
from ...signs_py import annotation_info, last_name, method_parameters, nodes_of, own_property, parsed_annotation, plain_data

PLAIN_CALLS = {
    'bool', 'bytes', 'dict', 'float', 'frozenset', 'int', 'list', 'set', 'str', 'tuple', 'type', 'copy', 'decode',
    'encode', 'get', 'items', 'join', 'keys', 'lower', 'split', 'strip', 'upper', 'values', 'extract', 'load',
    'read', 'parse', 'config', 'settings', 'options', 'data', 'content', 'text', 'name', 'path', 'url', 'time',
    'size', 'count', 'version', 'status', 'delay', 'hash', 'id', 'label', 'message', 'number', 'length', 'index',
    'params', 'default', 'defaults', 'result', 'results', 'cache', 'encoding', 'body', 'selector_list',
}


def plain_call(name):
    lower = name.lower()
    return lower in PLAIN_CALLS or any(part in lower for part in (
        'config', 'settings', 'options', 'data', 'content', 'text', 'name', 'path', 'url', 'time', 'size',
        'count', 'version', 'status', 'delay', 'hash', 'label', 'message', 'number', 'length', 'index', 'params',
        'result', 'cache', 'encoding', 'body', 'extract', 'load', 'read', 'parse', 'decode', 'encode', 'copy',
        'count', 'pages', 'acount', 'key'))


def call_kind(call, resolver):
    func = call.func
    if isinstance(func, ast.Attribute):
        if func.attr == '__class__':
            return 'self.__class__'
        if plain_call(func.attr):
            return None
        return func.attr
    if isinstance(func, ast.Name):
        if func.id[:1].isupper() or func.id.endswith(('_cls', '_class')):
            return func.id
        if plain_call(func.id) or func.id in ('super', 'object'):
            return None
        resolved = resolver.resolve_dotted(func)
        if resolved:
            last = resolved.rsplit('.', 1)[-1]
            if plain_call(last):
                return None
            return last
        return func.id
    return None


def object_value(value, local_calls, resolver, seen=None):
    """Does this value make an object (a class or a factory call), not plain data?"""
    seen = seen or set()
    if isinstance(value, ast.Call):
        return call_kind(value, resolver) is not None
    if isinstance(value, ast.Name):
        if value.id in seen or value.id not in local_calls:
            return False
        return object_value(local_calls[value.id], local_calls, resolver, seen | {value.id})
    return False


def assignments(nodes, method):
    """(line, target kind, field, key, value) for self.field = value, self.field[key] = value and setattr."""
    found = []
    params = set(method_parameters(method))
    for one in nodes:
        if isinstance(one, ast.Assign):
            targets, value = one.targets, one.value
        elif isinstance(one, ast.AnnAssign) and one.value is not None:
            targets, value = [one.target], one.value
        elif isinstance(one, ast.Call) and isinstance(one.func, ast.Name) and one.func.id == 'setattr' \
                and len(one.args) >= 3:
            target, key = one.args[0], one.args[1]
            if own_property(target) is None and isinstance(target, ast.Name) and target.id == 'self' \
                    and isinstance(key, ast.Constant) and isinstance(key.value, str):
                found.append((one.lineno, 'field', key.value, None, one.args[2], params))
            continue
        else:
            continue
        for target in targets:
            if isinstance(target, ast.Subscript):
                field = own_property(target.value)
                if field:
                    found.append((one.lineno, 'key', field, target.slice, value, params))
            else:
                field = own_property(target)
                if field:
                    found.append((one.lineno, 'field', field, None, value, params))
    return found


def empty_test(test, field, key=None):
    """The test asks whether self.field (or self.field[key]) is empty."""
    target = test
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        target = test.operand
    if isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.Is):
        target = test.left
        right = test.comparators[0]
        if not (isinstance(right, ast.Constant) and right.value is None):
            return False
    if isinstance(target, ast.Call) and isinstance(target.func, ast.Name) and target.func.id == 'hasattr' \
            and len(target.args) == 2 and isinstance(target.args[1], ast.Constant) and target.args[1].value == field:
        return True
    if key is None:
        return own_property(target) == field
    return isinstance(target, ast.Subscript) and own_property(target.value) == field and ast.dump(target.slice) == ast.dump(key)


def field_test(test, field, params):
    """The test checks the field empty (or non-empty), and any key is not a caller argument."""
    for one in ast.walk(test):
        if isinstance(one, ast.Subscript) and own_property(one.value) == field:
            names = {node.id for node in ast.walk(one.slice) if isinstance(node, ast.Name)}
            if names & params:
                return None
    for one in ast.walk(test):
        if isinstance(one, ast.Call) and isinstance(one.func, ast.Name) and one.func.id == 'hasattr' \
                and len(one.args) == 2 and isinstance(one.args[1], ast.Constant) and one.args[1].value == field:
            return field, None
    for one in ast.walk(test):
        if isinstance(one, ast.Compare) and len(one.ops) == 1 and isinstance(one.ops[0], (ast.Is, ast.IsNot)):
            target = one.left
            if own_property(target) == field:
                return field, None
        if isinstance(one, ast.UnaryOp) and isinstance(one.op, ast.Not) and own_property(one.operand) == field:
            return field, None
        if isinstance(one, ast.Subscript) and own_property(one.value) == field:
            return field, one.slice
    return None


class Sign:
    """The Lazy Load sign of Python."""

    def __init__(self):
        self.found = []  # (class, method, file, line, field, kind of object)

    def read(self, reader, tree, module, rel, resolver):
        for node, full in reader.classes:
            for method in node.body:
                if not isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                if method.returns is not None:
                    annotation = parsed_annotation(method.returns)
                    if annotation is not None:
                        base, item, collection = annotation_info(annotation, resolver)
                        if collection or not base or plain_data(base):
                            continue
                nodes = list(nodes_of(method.body))
                params = set(method_parameters(method))
                stores = assignments(nodes, method)
                local_calls = {}
                local_lines = {}
                for one in nodes:
                    if isinstance(one, ast.Assign):
                        for target in one.targets:
                            if isinstance(target, ast.Name) and isinstance(one.value, ast.Call):
                                local_calls[target.id] = one.value
                                local_lines[target.id] = one.lineno
                    elif isinstance(one, ast.AnnAssign) and isinstance(one.target, ast.Name) \
                            and isinstance(one.value, ast.Call):
                        local_calls[one.target.id] = one.value
                        local_lines[one.target.id] = one.lineno
                for guard in (one for one in nodes if isinstance(one, ast.If)):
                    field = None
                    key = None
                    for name in {own_property(one) for one in ast.walk(guard.test) if own_property(one)}:
                        field, key = field_test(guard.test, name, params) or (None, None)
                        if field:
                            break
                    if not field:
                        continue
                    # the guard must be the empty check, not any use of the field
                    if not empty_test(guard.test, field, key):
                        continue
                    made = []
                    for line, kind, store_field, store_key, value, _ in stores:
                        if store_field != field or line <= guard.lineno:
                            continue
                        if isinstance(value, ast.Name) and local_lines.get(value.id, line) <= guard.lineno:
                            continue
                        if any(part in field.lower() for part in ('count', 'pages', 'acount', 'key')):
                            continue
                        if key is not None and (store_key is None or ast.dump(store_key) != ast.dump(key)):
                            continue
                        if key is None and store_key is not None:
                            continue
                        if not object_value(value, local_calls, resolver):
                            continue
                        made.append((line, kind, store_key, value))
                    if not made:
                        continue
                    line, kind, store_key, value = made[0]
                    returns = [one for one in nodes if isinstance(one, ast.Return) and one.value is not None
                               and one.lineno > line]
                    gives = False
                    for one in returns:
                        if own_property(one.value) == field:
                            gives = True
                        elif isinstance(one.value, ast.Name) and isinstance(value, ast.Name) \
                                and one.value.id == value.id:
                            gives = True
                    if not gives:
                        continue
                    # with a full field the method must give the same field back: no raise may depend on it
                    if any(isinstance(one, ast.Raise) for one in nodes):
                        continue
                    made_kind = call_kind(value, resolver) if isinstance(value, ast.Call) else (
                        call_kind(local_calls.get(value.id), resolver) if isinstance(value, ast.Name)
                        and value.id in local_calls else None)
                    self.found.append((full, method.name, rel, method.lineno, field, made_kind))

    def join(self, records, types):
        for full, method, rel, line, field, made in self.found:
            if full not in types.all:
                continue
            add(types.all[full], 'lazy_load', full + '::' + method, rel, line, {full})
