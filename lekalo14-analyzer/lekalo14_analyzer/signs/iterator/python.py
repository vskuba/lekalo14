"""Iterator: a class makes an iterator of itself with __iter__."""
import ast

from ...sign_groups import join_one_class


def rows_of(node, name, rel, resolver):
    """The row of one class that makes an iterator of itself."""
    for one in node.body:
        if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef)) and one.name == '__iter__':
            return [('iterator', name, None, rel, one.lineno, set())]
    return []


class Sign:
    """The Iterator sign of Python."""

    def __init__(self):
        self.rows = []  # (kind, class, type it must be or None, file, line, names of the methods passed on)

    def read(self, reader, tree, module, rel, resolver):
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                self.rows.extend(rows_of(node, module + '.' + node.name if module else node.name, rel, resolver))

    def join(self, records, types):
        join_one_class(self.rows, types, only='iterator')


SIGN = Sign
