"""Adapter: a class answers for an interface of this project and hands the work to one kept object of a library."""
import ast

from ...sign_groups import add
from ...signs_py import is_abstract_method, nodes_of, own_property, plain_data


def collect(method):
    """All nodes of a method body with their parents, in one walk."""
    nodes = []
    parents = {}

    def walk(one):
        for child in ast.iter_child_nodes(one):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                continue
            nodes.append(child)
            parents[child] = one
            walk(child)

    for stmt in method.body:
        nodes.append(stmt)
        parents[stmt] = method
        walk(stmt)
    return nodes, parents


def ignored(call, parents):
    """The call stands alone as a statement, so nobody uses its answer."""
    node = call
    while isinstance(parents.get(node), ast.Await) and parents[node].value is node:
        node = parents[node]
    parent = parents.get(node)
    return isinstance(parent, ast.Expr) and parent.value is node


def alias_fields(nodes, fields):
    found = {}
    for one in nodes:
        value = None
        target = None
        if isinstance(one, ast.Assign) and len(one.targets) == 1:
            target, value = one.targets[0], one.value
        elif isinstance(one, ast.AnnAssign):
            target, value = one.target, one.value
        if isinstance(target, ast.Name) and isinstance(value, ast.Attribute):
            prop = own_property(value)
            if prop in fields:
                found[target.id] = prop
    return found


def call_field(call, fields, aliases):
    func = call.func
    if isinstance(func, ast.Attribute):
        if isinstance(func.value, ast.Attribute):
            prop = own_property(func.value)
            if prop in fields:
                return prop
        elif isinstance(func.value, ast.Name):
            if func.value.id == 'self' and func.attr in fields:
                return func.attr
            if func.value.id in aliases:
                return aliases[func.value.id]
    elif isinstance(func, ast.Name) and func.id in aliases:
        return aliases[func.id]
    return None


class Sign:
    """The Adapter sign of Python."""

    def __init__(self):
        self.abstract_methods = {}  # class -> abstract method names
        self.fields = {}  # class -> field -> (base class, item class, is a collection)
        self.delegations = {}  # class -> method -> field -> lines

    def read(self, reader, tree, module, rel, resolver):
        for node, full in reader.classes:
            methods = [one for one in node.body if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))]
            self.abstract_methods[full] = {one.name for one in methods if is_abstract_method(one)}
            self.fields[full] = dict(reader.class_fields.get(full, {}))
            if not any(not (isinstance(base, ast.Name) and base.id == 'object') for base in node.bases):
                continue
            fields = self.fields[full]
            if not any((base and not plain_data(base)) or (collection and item and not plain_data(item))
                       for base, item, collection in fields.values()):
                continue
            names = set(fields)
            found = {}
            for method in methods:
                nodes, parents = collect(method)
                aliases = alias_fields(nodes, names)
                for one in nodes:
                    if not isinstance(one, ast.Call):
                        continue
                    field = call_field(one, names, aliases)
                    if field is None or ignored(one, parents):
                        continue
                    found.setdefault(method.name, {}).setdefault(field, []).append(one.lineno)
            if found:
                self.delegations[full] = found

    def join(self, records, types):
        groups = {}
        for full, record in sorted(types.all.items()):
            if record['kind'] != 'class':
                continue
            fields = self.fields.get(full, {})
            foreign = []
            other = False
            for field, info in fields.items():
                base, item, collection = info
                if collection:
                    if (base and not plain_data(base)) or (item and not plain_data(item)):
                        other = True
                    continue
                if base and not plain_data(base):
                    if base in types.all:
                        other = True
                    elif not base.rsplit('.', 1)[-1].endswith('Container'):
                        foreign.append((field, base))
            if len(foreign) != 1 or other:
                continue
            foreign_fields = {field for field, _ in foreign}
            delegations = self.delegations.get(full, {})
            parents = list(dict.fromkeys(record['ext'] + record['impl']))
            for parent in parents:
                if parent not in types.all:
                    continue
                info = types.all[parent]
                if info['kind'] not in ('interface', 'abstract') and not self.abstract_methods.get(parent):
                    continue
                interface_methods = {one for one in info['methods'] if one not in ('__init__', '__new__', '__del__')}
                if not interface_methods:
                    continue
                need = 1 if len(interface_methods) == 1 else 2
                methods_ok = [method for method in interface_methods
                              if any(line for field in foreign_fields
                                     for line in delegations.get(method, {}).get(field, ()))]
                if len(methods_ok) < need:
                    continue
                lines = [line for method in methods_ok for field in foreign_fields
                         for line in delegations.get(method, {}).get(field, ())]
                groups.setdefault(parent, []).append((full, record['file'], min(lines)))
        for parent, rows in groups.items():
            adapter, rel, line = rows[0]
            parts = {one[0] for one in rows}
            add(types.all[adapter], 'adapter', parent, rel, line, parts)
