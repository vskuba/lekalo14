"""Composite: a class walks a held list of parts and calls the same method on each part."""
import ast

from ...sign_groups import join_one_class
from ...signs_py import given_objects, own_property


def rows_of(node, name, rel, resolver):
    """The rows of one class that walks a held list and calls the same method on each part."""
    methods = [one for one in node.body if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))]
    _given, lists = given_objects(methods, resolver)
    for method in methods:
        for one in ast.walk(method):
            if not (isinstance(one, ast.For) and own_property(one.iter) in lists and isinstance(one.target, ast.Name)):
                continue
            if any(isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == method.name
                   and isinstance(call.func.value, ast.Name) and call.func.value.id == one.target.id
                   for call in ast.walk(one)):
                return [('composite', name, lists[own_property(one.iter)], rel, one.lineno, set())]
    return []


class Sign:
    """The Composite sign of Python."""

    def __init__(self):
        self.rows = []  # (kind, class, type it must be or None, file, line, names of the methods passed on)

    def read(self, reader, tree, module, rel, resolver):
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                self.rows.extend(rows_of(node, module + '.' + node.name if module else node.name, rel, resolver))

    def join(self, records, types):
        join_one_class(self.rows, types, only='composite')


SIGN = Sign
