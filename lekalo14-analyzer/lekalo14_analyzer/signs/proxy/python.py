"""Proxy: a wrapper that decides about access, or gives what it has kept, before calling a held object."""
import ast

from ...sign_groups import join_one_class
from ...signs_py import decided_kind, forwards_of, given_objects


def rows_of(node, name, rel, resolver):
    """The rows of one class whose methods decide about access or give what they have kept."""
    methods = [one for one in node.body if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))]
    given, _lists = given_objects(methods, resolver)
    rows, seen = [], set()
    for of_type, calls in forwards_of(methods, given).items():
        if len({held for _, _, _, held in calls}) > 1:
            continue  # a node with two sides, not a wrapper
        kind = decided_kind(calls)
        if kind != 'decorator' and kind not in seen:
            seen.add(kind)
            rows.append((kind, name, of_type, rel, calls[0][0].lineno, {own for _, _, own, _ in calls}))
    return rows


class Sign:
    """The Proxy sign of Python."""

    def __init__(self):
        self.rows = []  # (kind, class, type it must be or None, file, line, names of the methods passed on)

    def read(self, reader, tree, module, rel, resolver):
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                self.rows.extend(rows_of(node, module + '.' + node.name if module else node.name, rel, resolver))

    def join(self, records, types):
        join_one_class(self.rows, types, only='proxy')


SIGN = Sign
