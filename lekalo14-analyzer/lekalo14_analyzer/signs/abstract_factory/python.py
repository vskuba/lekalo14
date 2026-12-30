"""Abstract Factory: every abstract method of a parent makes an object of another kind, each child makes its own."""
import ast

from ...sign_groups import add
from ...signs_py import class_made, is_abstract_method, nodes_of


def makes(method, resolver, methods):
    """The class a method makes in every return, or None; it may first ask a factory it keeps for the same."""
    nodes = list(nodes_of(method.body))
    local = {one.targets[0].id: one.value for one in nodes
             if isinstance(one, ast.Assign) and len(one.targets) == 1 and isinstance(one.targets[0], ast.Name)}
    kinds = set()
    for one in nodes:
        if isinstance(one, ast.Return):
            value = local.get(one.value.id) if isinstance(one.value, ast.Name) else one.value
            if isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute) and value.func.attr == method.name:
                continue
            kinds.add(class_made(value, resolver, methods) if isinstance(value, ast.Call) else None)
    return kinds.pop() if len(kinds) == 1 else None


class Sign:
    """The Abstract Factory sign of Python."""

    def __init__(self):
        self.abstract = {}  # class -> {abstract method: line}
        self.made = {}  # class -> {method: the class it makes, or None}

    def read(self, reader, tree, module, rel, resolver):
        for node, full in reader.classes:
            methods = {one.name: one for one in node.body if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))}
            self.abstract[full] = {name: one.lineno for name, one in methods.items() if is_abstract_method(one)}
            self.made[full] = {name: makes(one, resolver, methods) for name, one in methods.items()
                               if not is_abstract_method(one)}

    def join(self, records, types):
        for parent, steps in sorted(self.abstract.items()):
            if parent not in types.all or len(steps) < 2:
                continue
            families = {}  # child -> the classes it makes, all different
            for child in types.below(parent):
                kinds = [self.made.get(child, {}).get(name) for name in steps]
                if all(kinds) and len(set(kinds)) == len(kinds):
                    families[child] = set(kinds)
            # two children with nothing in common: each makes a family of its own
            whole = {one for one, made in families.items()
                     if any(not made & other for two, other in families.items() if two != one)}
            if len(whole) >= 2:
                add(types.all[parent], 'abstract_factory', parent, types.all[parent]['file'], min(steps.values()),
                    {parent} | whole)


SIGN = Sign
