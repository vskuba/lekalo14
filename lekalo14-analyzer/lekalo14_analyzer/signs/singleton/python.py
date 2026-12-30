"""Singleton: a class keeps the one object its __new__ made and hands it out again."""
import ast

from ...sign_groups import join_one_class


def rows_of(node, name, rel, resolver):
    """The row of one class whose __new__ keeps the one object it made."""
    for one in node.body:
        if not isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef)) or one.name != '__new__':
            continue
        kept = next((keep for keep in ast.walk(one) if isinstance(keep, ast.Assign)
                     and isinstance(keep.targets[0], ast.Attribute)
                     and isinstance(keep.targets[0].value, ast.Name) and keep.targets[0].value.id in ('cls', node.name)
                     and isinstance(keep.value, ast.Call) and isinstance(keep.value.func, ast.Attribute)
                     and keep.value.func.attr == '__new__'), None)
        if kept:
            return [('singleton', name, None, rel, kept.lineno, set())]
    return []


class Sign:
    """The Singleton sign of Python."""

    def __init__(self):
        self.rows = []  # (kind, class, type it must be or None, file, line, names of the methods passed on)

    def read(self, reader, tree, module, rel, resolver):
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                self.rows.extend(rows_of(node, module + '.' + node.name if module else node.name, rel, resolver))

    def join(self, records, types):
        join_one_class(self.rows, types, only='singleton')


SIGN = Sign
