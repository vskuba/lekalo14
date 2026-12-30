"""State: a context calls a field, and the field really changes to another member of its family."""
import ast

from ...signs.state._join import join_states
from ...signs_py import own_property


class Sign:
    """The State sign of Python."""

    def __init__(self):
        self.state_calls = []  # (context, family, field, file, line)
        self.state_writes = []  # (writer, target or None, field, assigned class, file, line, writing method)
        self.setters = {}  # context -> method -> field
        self.setter_calls = []  # (writer, target or None, method, assigned class, file, line, calling method)
        self.callers = {}  # class -> method -> {methods that call it on self}

    def read(self, reader, tree, module, rel, resolver):
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                self.read_class(reader, node, module + '.' + node.name if module else node.name, rel, resolver)

    def read_class(self, reader, node, class_name, rel, resolver):
        """Calls on a state field, and the places that put another state into it."""
        fields = reader.class_fields.get(class_name, {})
        params = reader.class_params.get(class_name, {})
        registries = reader.registries
        methods = [one for one in node.body if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))]
        for method in methods:
            for one in ast.walk(method):
                if isinstance(one, ast.Call) and isinstance(one.func, ast.Attribute) and own_property(one.func.value) is not None:
                    self.callers.setdefault(class_name, {}).setdefault(one.func.attr, set()).add(method.name)
        for method in methods:
            if method.name == '__init__':
                continue
            local = {one.arg for one in method.args.args + method.args.kwonlyargs}
            for stmt in ast.walk(method):
                if isinstance(stmt, ast.Assign):
                    for target in stmt.targets:
                        prop = own_property(target)
                        if prop is not None and isinstance(stmt.value, ast.Name) and stmt.value.id in local:
                            self.setters.setdefault(class_name, {})[method.name] = prop
        for method in methods:
            for one in ast.walk(method):
                if isinstance(one, ast.Call) and isinstance(one.func, ast.Attribute):
                    prop = own_property(one.func.value)
                    if prop is not None and prop in fields:
                        info = fields[prop]
                        if info[0] and not info[2]:
                            self.state_calls.append((class_name, info[0], prop, rel, one.lineno))
                    target_type = reader.receiver_type(one.func.value, class_name, fields, params, resolver, registries)
                    for arg in one.args:
                        arg_info = reader.value_info(arg, resolver, fields, params, class_name, registries)
                        if arg_info[0]:
                            self.setter_calls.append((class_name, target_type, one.func.attr, arg_info[0], rel, one.lineno, method.name))
                elif isinstance(one, ast.Assign) and method.name != '__init__':
                    for target in one.targets:
                        prop = own_property(target)
                        if prop is not None:
                            info = reader.value_info(one.value, resolver, fields, params, class_name, registries)
                            if info[0]:
                                self.state_writes.append((class_name, class_name, prop, info[0], rel, one.lineno, method.name))
                        elif isinstance(target, ast.Attribute):
                            target_type = reader.receiver_type(target.value, class_name, fields, params, resolver, registries)
                            info = reader.value_info(one.value, resolver, fields, params, class_name, registries)
                            if info[0]:
                                self.state_writes.append((class_name, target_type, target.attr, info[0], rel, one.lineno, method.name))
                elif isinstance(one, ast.AnnAssign) and method.name != '__init__':
                    prop = own_property(one.target)
                    if prop is not None:
                        info = reader.value_info(one.value, resolver, fields, params, class_name, registries)
                        if info[0]:
                            self.state_writes.append((class_name, class_name, prop, info[0], rel, one.lineno, method.name))

    def join(self, records, types):
        join_states(self.state_calls, self.state_writes, self.setters, self.setter_calls, types,
                    self.callers, {name: {'__init__'} for name in self.callers})


SIGN = Sign
