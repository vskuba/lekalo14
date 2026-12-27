"""Null Object: a class whose every own method does nothing, answering for a parent with real work."""
import ast

from ...sign_groups import add
from ...signs_py import (annotation_info, body_statements, is_abstract_method, last_name, parsed_annotation)


def annotation_name(node):
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        for side in (node.left, node.right):
            name = annotation_name(side)
            if name and name != 'NoneType':
                return name
        return None
    if isinstance(node, ast.Subscript):
        head = last_name(node.value)
        if head in ('Optional', 'Union', 'Annotated'):
            inner = node.slice
            for one in inner.elts if isinstance(inner, ast.Tuple) else [inner]:
                name = annotation_name(one)
                if name and name != 'NoneType':
                    return name
            return None
        if head in ('list', 'List', 'tuple', 'Tuple', 'set', 'Set', 'Sequence', 'Iterable', 'Collection',
                    'MutableSequence', 'dict', 'Dict', 'Mapping', 'MutableMapping'):
            return 'collection'
        return head
    if isinstance(node, ast.Constant) and node.value is None:
        return 'NoneType'
    return last_name(node)


def annotation_base(method, resolver):
    if method.returns is None:
        return None
    node = parsed_annotation(method.returns)
    if node is None:
        return None
    base, item, collection = annotation_info(node, resolver)
    if collection:
        return 'collection'
    if base:
        return base.rsplit('.', 1)[-1]
    return annotation_name(node)


def neutral(value, method, resolver):
    if value is None:
        return True
    if isinstance(value, ast.Name) and value.id == 'self':
        return True
    if isinstance(value, ast.Constant):
        if value.value is None:
            return True
        base = annotation_base(method, resolver)
        if base == 'bool':
            return value.value is False
        if base in ('int', 'float'):
            return value.value == 0
        if base == 'str':
            return value.value == ''
        return False
    if isinstance(value, ast.List) and not value.elts:
        return annotation_base(method, resolver) in ('list', 'Sequence', 'Iterable', 'Collection', 'collection')
    if isinstance(value, ast.Dict) and not value.keys:
        return annotation_base(method, resolver) in ('dict', 'Mapping', 'MutableMapping', 'collection')
    if isinstance(value, ast.Set) and not value.elts:
        return annotation_base(method, resolver) in ('set', 'Set', 'collection')
    if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == 'set' and not value.args:
        return annotation_base(method, resolver) in ('set', 'Set', 'collection')
    return False


def does_nothing(method, resolver):
    body = body_statements(method.body)
    if not body:
        return True
    for one in body:
        if isinstance(one, ast.Pass):
            continue
        if isinstance(one, ast.Return) and neutral(one.value, method, resolver):
            continue
        return False
    return True


def real_work(method, resolver):
    return not is_abstract_method(method) and not does_nothing(method, resolver)


class Sign:
    """The Null Object sign of Python."""

    def __init__(self):
        self.classes = {}  # class -> (node, file, methods, no-op, real work)

    def read(self, reader, tree, module, rel, resolver):
        for node, full in reader.classes:
            methods = [one for one in node.body if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))]
            noops = {one.name: does_nothing(one, resolver) for one in methods}
            works = {one.name: real_work(one, resolver) for one in methods}
            self.classes[full] = (node, rel, methods, noops, works)

    def join(self, records, types):
        for full, (node, rel, methods, noops, works) in sorted(self.classes.items()):
            if full not in types.all or not methods:
                continue
            if any(is_abstract_method(one) for one in methods):
                continue
            if any(one in types.all for one in types.below(full)):
                continue  # a base class with its own subclasses is an abstract base, not a null implementation
            if any(part in ('tests', 'test') for part in rel.split('/')[:-1]):
                continue
            if not all(noops[one.name] for one in methods):
                continue
            parents = [one for one in types.above(full) if one in types.all]
            if not parents:
                continue
            direct = types.all[full].get('ext', []) + types.all[full].get('impl', [])
            parent = next((one for one in direct if one in self.classes), None)
            if parent is None:
                continue
            parent_node, _, parent_methods, parent_noops, parent_works = self.classes[parent]
            # the parent calls its children to fill a method in; a hook every class may leave empty is no contract
            contract = {one.name for one in parent_methods if is_abstract_method(one)}
            if not contract:
                continue
            inherited = set(contract)
            for one in parents:  # abstracts the higher ancestors still leave open
                if one in self.classes and one != parent:
                    inherited |= {m.name for m in self.classes[one][2] if is_abstract_method(m)}
            written = {one.name for one in methods}
            if not inherited <= written:
                continue  # a class that leaves an abstract open is not an answer, it cannot even be made
            real = []
            for sibling in types.below(parent):
                if sibling == full or sibling not in self.classes:
                    continue
                _, _, sibling_methods, _, sibling_works = self.classes[sibling]
                if any(one.name in inherited and sibling_works.get(one.name) for one in sibling_methods):
                    real.append(sibling)
            if not real:
                continue
            parts = {parent, full, *real}
            line = parent_methods[0].lineno if parent_methods else parent_node.lineno
            add(types.all[parent], 'null_object', parent, types.all[parent]['file'], line, parts)
