"""Factory Method: a parent calls its own method, and its children return a new object from it."""
import ast

from ...signs.factory_method._join import join_factory_methods


def read_methods(node, module, resolver):
    """Which methods a class calls on itself, and what the methods that only create return."""
    found = {}
    for method in node.body:
        if not isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        returns = [one.value for one in ast.walk(method) if isinstance(one, ast.Return)]
        made = [resolver.resolve_dotted(one.func) if isinstance(one, ast.Call) and isinstance(one.func, (ast.Name, ast.Attribute))
                else None for one in returns]
        found.setdefault(method.name, {})['creates'] = made if made and all(made) else []
        for one in ast.walk(method):
            if (isinstance(one, ast.Call) and isinstance(one.func, ast.Attribute)
                    and isinstance(one.func.value, ast.Name) and one.func.value.id == 'self'):
                found.setdefault(one.func.attr, {}).setdefault('called', one.lineno)
    return found


class Sign:
    """The Factory Method sign of Python."""

    def __init__(self):
        self.methods = {}  # class -> method -> {'called': line, 'creates': the classes it returns}

    def read(self, reader, tree, module, rel, resolver):
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                self.methods[module + '.' + node.name if module else node.name] = read_methods(node, module, resolver)

    def join(self, records, types):
        # a method that returns text or a foreign object creates nothing of this project
        ours = {name: {one: {**facts, 'creates': bool(facts['creates']) and set(facts['creates']) <= set(types.all)} if 'creates' in facts else facts
                       for one, facts in own.items()} for name, own in self.methods.items()}
        join_factory_methods(ours, types)


SIGN = Sign
