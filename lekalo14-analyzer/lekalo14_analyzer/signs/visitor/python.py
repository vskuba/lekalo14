"""Visitor: a class asks the visited object for a visit_* method and gives itself to it."""
import ast

from ...sign_groups import join_one_class


def rows_of(node, name, rel, resolver):
    """The row of one class that asks a visited object for a visit_* method and gives itself to it."""
    for method in node.body:
        if not isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        params = [one.arg for one in method.args.args[1:]]
        for one in ast.walk(method):
            if isinstance(one, ast.Call) and isinstance(one.func, ast.Attribute):
                source = one.func.value.id if isinstance(one.func.value, ast.Name) else None
                if (source in params and one.func.attr.startswith('visit') and one.args
                        and isinstance(one.args[0], ast.Name) and one.args[0].id == 'self'):
                    return [('visitor', name, None, rel, one.lineno, {method.name})]
    return []


class Sign:
    """The Visitor sign of Python."""

    def __init__(self):
        self.rows = []  # (kind, class, type it must be or None, file, line, names of the methods passed on)

    def read(self, reader, tree, module, rel, resolver):
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                self.rows.extend(rows_of(node, module + '.' + node.name if module else node.name, rel, resolver))

    def join(self, records, types):
        join_one_class(self.rows, types, only='visitor')


SIGN = Sign
