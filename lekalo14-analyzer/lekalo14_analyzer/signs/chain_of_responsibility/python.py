"""Chain of Responsibility: a handler does the work itself on some way and passes the rest on."""
import ast

from ...sign_groups import join_one_class
from ...signs_py import decided_kind, forwards_of, given_objects


def rows_of(node, name, rel, resolver):
    """The rows of one class that does the work itself on some way and passes the rest on."""
    methods = [one for one in node.body if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))]
    given, _lists = given_objects(methods, resolver)
    rows, seen = [], set()

    def add(place, of_type=None, same=()):
        if 'chain_of_responsibility' not in seen:
            seen.add('chain_of_responsibility')
            rows.append(('chain_of_responsibility', name, of_type, rel, place.lineno, set(same)))

    for method in methods:
        params = [one.arg for one in method.args.args[1:]]
        for one in ast.walk(method):
            if isinstance(one, ast.Call) and isinstance(one.func, ast.Attribute):
                source = one.func.value.id if isinstance(one.func.value, ast.Name) else None
                if one.func.attr == method.name and source in params and len(params) > 1 and source.startswith('next'):
                    add(one, same=[method.name])
            elif isinstance(one, ast.Call) and isinstance(one.func, ast.Name) and one.func.id in params and one.func.id in ('next', 'call_next', 'next_'):
                add(one, same=[method.name])
    for of_type, calls in forwards_of(methods, given).items():
        if len({held for _, _, _, held in calls}) > 1:
            continue  # a node with two sides, not a wrapper
        if decided_kind(calls) == 'chain_of_responsibility':
            add(calls[0][0], of_type, {own for _, _, own, _ in calls})
    return rows


class Sign:
    """The Chain of Responsibility sign of Python."""

    def __init__(self):
        self.rows = []  # (kind, class, type it must be or None, file, line, names of the methods passed on)

    def read(self, reader, tree, module, rel, resolver):
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                self.rows.extend(rows_of(node, module + '.' + node.name if module else node.name, rel, resolver))

    def join(self, records, types):
        join_one_class(self.rows, types, only='chain_of_responsibility')


SIGN = Sign
