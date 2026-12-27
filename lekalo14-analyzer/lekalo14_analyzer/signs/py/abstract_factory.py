"""Abstract Factory: an interface with two or more abstract methods, each making a different kind of object."""
import ast

from ...sign_groups import add
from ...signs_py import annotation_info, is_abstract_method, nodes_of, parsed_annotation, plain_data

PLAIN_CALLS = {
    'bool', 'bytes', 'complex', 'dict', 'divmod', 'float', 'format', 'frozenset', 'getattr', 'hasattr', 'int',
    'isinstance', 'len', 'list', 'max', 'min', 'range', 'repr', 'set', 'sorted', 'str', 'sum', 'tuple', 'type',
    'zip', 'copy', 'decode', 'encode', 'get', 'items', 'join', 'keys', 'lower', 'pop', 'replace', 'split',
    'strip', 'upper', 'values', 'append', 'extend', 'insert', 'add', 'update', 'can_fetch', 'is_allowed',
    'allowed', 'exists', 'listdir', 'fetchall', 'get_rowcount', 'lastrow_has_defaults', 'check', 'validate',
    'delete', 'put', 'ensure', 'get_multi', 'mget', 'incr', 'expire', 'read', 'write', 'download_as_bytes',
    '_result_value', '_set_with_state', '_get', '_set', '_delete', '_mget', '_incr', '_read', '_write', '_put',
}
PLAIN_PARTS = (
    'sql', 'name', 'path', 'url', 'time', 'size', 'count', 'version', 'status', 'delay', 'sitemap', 'allowed',
    'exists', 'listdir', 'hash', 'label', 'message', 'text', 'number', 'length', 'index', 'params', 'options',
    'settings', 'data', 'content', 'decode', 'encode', 'serialize', 'deserialize', 'format', 'join', 'split',
    'strip', 'lower', 'upper', 'replace', 'pop', 'values', 'keys', 'items', 'scalar', 'fetchall', 'rowcount',
    'defaults', 'check', 'validate',
)


def local_calls(method):
    """Names of local variables assigned a call in a method."""
    found = {}
    for one in ast.walk(method):
        if isinstance(one, ast.Assign):
            for target in one.targets:
                if isinstance(target, ast.Name) and isinstance(one.value, ast.Call):
                    found[target.id] = one.value
        elif isinstance(one, ast.AnnAssign) and isinstance(one.target, ast.Name) and isinstance(one.value, ast.Call):
            found[one.target.id] = one.value
    return found


def plain_call(name):
    lower = name.lower()
    if lower in PLAIN_CALLS:
        return True
    return any(part in lower for part in PLAIN_PARTS)


def call_kind(call, resolver):
    """The class or factory a call makes, or None for a plain-data call."""
    func = call.func
    if isinstance(func, ast.Attribute):
        if func.attr == '__class__':
            return 'self.__class__'
        if plain_call(func.attr):
            return None
        return func.attr
    if isinstance(func, ast.Name):
        if plain_call(func.id) or func.id in ('super', 'object'):
            return None
        resolved = resolver.resolve_dotted(func)
        if resolved:
            last = resolved.rsplit('.', 1)[-1]
            if plain_data(resolved) or plain_call(last):
                return None
            return last
        if func.id.endswith(('_cls', '_class')) or func.id[:1].isupper():
            return func.id
        return func.id
    return None


def value_kind(value, method, resolver, seen=None):
    """(kind, makes an object, plain data) of a returned value."""
    seen = seen or set()
    if value is None:
        return None, False, True
    if isinstance(value, ast.Constant) or isinstance(value, (ast.List, ast.Tuple, ast.Set, ast.Dict)):
        return None, False, True
    if isinstance(value, (ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare, ast.IfExp)):
        return None, False, True
    if isinstance(value, ast.Call):
        kind = call_kind(value, resolver)
        if kind is None:
            return None, False, True
        return kind, True, False
    if isinstance(value, ast.Name):
        if value.id in seen:
            return None, False, True
        assigned = local_calls(method).get(value.id)
        if assigned is not None:
            return value_kind(assigned, method, resolver, seen | {value.id})
        return None, False, True
    if isinstance(value, ast.Attribute):
        return None, False, True
    return None, False, True


def method_facts(method, resolver):
    """(kinds, makes, plain) for the return values of a method."""
    returns = [one.value for one in ast.walk(method) if isinstance(one, ast.Return)]
    if not returns:
        return set(), False, True
    kinds = set()
    makes = False
    plain = False
    for value in returns:
        kind, made, data = value_kind(value, method, resolver)
        if data:
            plain = True
        if kind:
            kinds.add(kind)
        if made:
            makes = True
    return kinds, makes, plain


def annotation_fact(method, resolver):
    """(plain, kind) from the return annotation of an abstract method, or None when it has none."""
    if method.returns is None:
        return None
    node = parsed_annotation(method.returns)
    if node is None:
        return None
    base, item, collection = annotation_info(node, resolver)
    if collection or not base or plain_data(base) or base.rsplit('.', 1)[-1].endswith('Module'):
        return True, None
    return False, base


class Sign:
    """The Abstract Factory sign of Python."""

    def __init__(self):
        self.methods = {}  # class -> method -> node
        self.abstract = {}  # class -> {method names}
        self.facts = {}  # class -> method -> (kinds, makes, plain)
        self.annotations = {}  # class -> method -> (plain, kind) or None

    def read(self, reader, tree, module, rel, resolver):
        for node, full in reader.classes:
            methods = {}
            abstract = set()
            for one in node.body:
                if not isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                methods[one.name] = one
                if is_abstract_method(one):
                    abstract.add(one.name)
            self.methods[full] = methods
            self.abstract[full] = abstract
            self.facts[full] = {name: method_facts(one, resolver) for name, one in methods.items()}
            self.annotations[full] = {name: annotation_fact(one, resolver) for name, one in methods.items()}

    def join(self, records, types):
        for parent, abstract in sorted(self.abstract.items()):
            if parent not in types.all:
                continue
            choices = []
            for name in sorted(abstract):
                parent_ann = self.annotations.get(parent, {}).get(name)
                if parent_ann is not None and parent_ann[0]:
                    continue
                if parent_ann is not None and parent_ann[1] not in types.all:
                    continue
                children = []
                for child in types.below(parent):
                    method = self.methods.get(child, {}).get(name)
                    if method is None or is_abstract_method(method):
                        continue
                    kinds, makes, plain = self.facts.get(child, {}).get(name, (set(), False, True))
                    if plain or not makes:
                        continue
                    if parent_ann is not None:
                        kinds = {parent_ann[1]}
                    if not kinds:
                        continue
                    children.append((child, kinds))
                makers = {child for child, _ in children}
                if len(makers) < 2:
                    continue
                kinds = set().union(*(one for _, one in children))
                choices.append((name, makers, kinds))
            if len(choices) < 2:
                continue
            # Each making method must give a kind no other one gives.
            distinct = True
            for index, (_, _, kinds) in enumerate(choices):
                for other_index, (_, _, other) in enumerate(choices):
                    if index != other_index and kinds & other:
                        distinct = False
            if not distinct:
                continue
            parts = {parent}
            for _, makers, _ in choices:
                parts |= makers
            first = choices[0][0]
            line = self.methods[parent][first].lineno
            add(types.all[parent], 'abstract_factory', parent, types.all[parent]['file'], line, parts)
