"""Lazy Load: a method makes an object only when its own field is empty, keeps it there and gives the field back."""
import ast

from ...sign_groups import add
from ...signs_py import class_made, nodes_of, own_property


def leaves(steps):
    """Whether the steps end the method."""
    return bool(steps) and isinstance(steps[-1], ast.Return)


def said_empty(test):
    """(field, True when the test says the field is empty), or (None, None)."""
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        field, empty = said_empty(test.operand)
        return (field, not empty) if field else (None, None)
    if isinstance(test, ast.Compare) and len(test.ops) == 1:
        left, right = test.left, test.comparators[0]
        if isinstance(right, ast.Constant) and right.value is None and own_property(left):
            return own_property(left), isinstance(test.ops[0], (ast.Is, ast.Eq))
        if isinstance(left, ast.Constant) and isinstance(left.value, str) and isinstance(right, ast.Attribute) \
                and right.attr == '__dict__' and own_property(right):
            return left.value, isinstance(test.ops[0], ast.NotIn)
    if isinstance(test, ast.Call) and isinstance(test.func, ast.Name) and test.func.id == 'hasattr' \
            and len(test.args) == 2 and isinstance(test.args[0], ast.Name) and test.args[0].id == 'self' \
            and isinstance(test.args[1], ast.Constant):
        return test.args[1].value, False
    if own_property(test):
        return own_property(test), False
    return None, None


def gives(value, field, held):
    return own_property(value) == field or isinstance(value, ast.Name) and value.id in held


class Sign:
    """The Lazy Load sign of Python."""

    def __init__(self):
        self.found = []  # (class, method, file, line)

    def read(self, reader, tree, module, rel, resolver):
        for node, full in reader.classes:
            methods = {one.name: one for one in node.body if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))}
            for method in methods.values():
                line = self.made_once(method, methods, resolver)
                if line:
                    self.found.append((full, method.name, rel, line))

    @staticmethod
    def made_once(method, methods, resolver):
        """The line that makes the object, or None."""
        body = method.body
        for at, step in enumerate(body):
            if not isinstance(step, ast.If):
                continue
            field, empty = said_empty(step.test)
            if not field:
                continue
            # the steps of an empty field, and those after them; a full field goes around the first ones
            if empty and not step.orelse:
                making, after = step.body, body[at + 1:]
            elif not empty and leaves(step.body) and own_property(step.body[-1].value) == field and not step.orelse:
                making, after = body[at + 1:], []
            else:
                continue
            whole = list(nodes_of(body))
            if any(isinstance(one, ast.Raise) for one in whole):
                continue
            nodes = list(nodes_of(making))
            made, held, line = {}, set(), None
            for one in nodes:
                if not isinstance(one, ast.Assign):
                    continue
                value = made.get(one.value.id) if isinstance(one.value, ast.Name) else one.value
                if not (isinstance(value, ast.Call) and class_made(value, resolver, methods)):
                    continue
                names = {to.id for to in one.targets if isinstance(to, ast.Name)}
                made.update(dict.fromkeys(names, value))
                if any(own_property(to) == field for to in one.targets):
                    line = one.lineno
                    held |= names | ({one.value.id} if isinstance(one.value, ast.Name) else set())
            if line is None:
                continue
            ends = [one for one in list(nodes_of(making)) + list(nodes_of(after)) if isinstance(one, ast.Return)]
            last = after or making
            # every way gives the field back, the last step too; outside the making only the field itself
            if leaves(last) and all(one.value is not None and gives(one.value, field, held) for one in ends) \
                    and (not after or own_property(after[-1].value) == field):
                return line
        return None

    def join(self, records, types):
        for full, method, rel, line in self.found:
            if full in types.all:
                add(types.all[full], 'lazy_load', full + '::' + method, rel, line, {full})


SIGN = Sign
