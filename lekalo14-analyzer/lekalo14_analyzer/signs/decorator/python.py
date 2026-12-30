"""Decorator: a wrapper that always passes the call to a held object on, unchanged."""
import ast

from ...sign_groups import join_one_class
from ...signs_py import decided_kind, forwards_of, given_objects


def rows_of(node, name, rel, resolver):
    """The rows of one class whose methods always pass the call to a held object on."""
    methods = [one for one in node.body if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))]
    given, _lists = given_objects(methods, resolver)
    for of_type, calls in forwards_of(methods, given).items():
        if len({held for _, _, _, held in calls}) > 1:
            continue  # a node with two sides, not a wrapper
        if decided_kind(calls) == 'decorator':
            return [('decorator', name, of_type, rel, calls[0][0].lineno,
                     {own for _, _, own, _ in calls})]
    return []


class Sign:
    """The Decorator sign of Python."""

    def __init__(self):
        self.rows = []  # (kind, class, type it must be or None, file, line, names of the methods passed on)

    def read(self, reader, tree, module, rel, resolver):
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                self.rows.extend(rows_of(node, module + '.' + node.name if module else node.name, rel, resolver))

    def join(self, records, types):
        join_one_class(self.rows, types, only='decorator')


SIGN = Sign
