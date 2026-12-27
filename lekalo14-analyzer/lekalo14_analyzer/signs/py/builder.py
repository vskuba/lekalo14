"""Builder: a class fills its own fields step by step, each step gives the builder back, and a method makes another object from them."""
import ast

from ...sign_groups import add
from ...signs_py import body_statements, nodes_of, own_property, plain_data

TEXT_LIBRARIES = {'json', 'yaml', 'csv', 'toml', 'xml', 'html', 'textwrap', 'pprint', 'urllib', 're'}


def field_of_target(target):
    if isinstance(target, ast.Attribute):
        return own_property(target)
    if isinstance(target, ast.Subscript):
        return own_property(target.value)
    return None


def filled_fields(method):
    """Own fields that a method sets or fills."""
    found = set()
    for one in nodes_of(method.body):
        if isinstance(one, ast.Assign):
            for target in one.targets:
                field = field_of_target(target)
                if field:
                    found.add(field)
        elif isinstance(one, (ast.AnnAssign, ast.AugAssign)):
            field = field_of_target(one.target)
            if field:
                found.add(field)
        elif isinstance(one, ast.Call) and isinstance(one.func, ast.Attribute):
            if one.func.attr in ('append', 'extend', 'add', 'update', 'insert', 'setdefault', 'pop', 'remove'):
                field = field_of_target(one.func.value)
                if field:
                    found.add(field)
    return found


def returns_self(method):
    body = body_statements(method.body)
    if not body:
        return False
    last = body[-1]
    return isinstance(last, ast.Return) and isinstance(last.value, ast.Name) and last.value.id == 'self'


def self_fields(node, fields):
    found = set()
    for one in ast.walk(node):
        if isinstance(one, ast.Attribute):
            prop = own_property(one)
            if prop in fields:
                found.add(prop)
    return found


def calls_in(method):
    """Return statements with the call that makes the returned object and the values it is given."""
    made = {}
    extras = {}
    returns = []
    for one in nodes_of(method.body):
        if isinstance(one, ast.Assign):
            for target in one.targets:
                if isinstance(target, ast.Name) and isinstance(one.value, ast.Call):
                    made[target.id] = one.value
                elif isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
                    extras.setdefault(target.value.id, []).append(one.value)
        elif isinstance(one, ast.AnnAssign):
            if isinstance(one.target, ast.Name) and isinstance(one.value, ast.Call):
                made[one.target.id] = one.value
            elif isinstance(one.target, ast.Attribute) and isinstance(one.target.value, ast.Name):
                extras.setdefault(one.target.value.id, []).append(one.value)
        elif isinstance(one, ast.Return):
            returns.append(one)
    found = []
    for one in returns:
        if one.value is None:
            continue
        if isinstance(one.value, ast.Call):
            call = one.value
            arguments = list(call.args) + [kw.value for kw in call.keywords]
            found.append((call, arguments))
        elif isinstance(one.value, ast.Name) and one.value.id in made:
            call = made[one.value.id]
            arguments = list(call.args) + [kw.value for kw in call.keywords] + extras.get(one.value.id, [])
            found.append((call, arguments))
    return found


class Sign:
    """The Builder sign of Python."""

    def __init__(self):
        self.found = []  # (class, file, line)

    def read(self, reader, tree, module, rel, resolver):
        for node, full in reader.classes:
            methods = [one for one in node.body if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))]
            fluent = []
            fluent_fields = set()
            for method in methods:
                if not returns_self(method):
                    continue
                fields = filled_fields(method)
                if fields:
                    fluent.append(method.name)
                    fluent_fields |= fields
            if len(fluent) < 3:
                continue
            for method in methods:
                if method.name in fluent:
                    continue
                for call, arguments in calls_in(method):
                    func = call.func
                    if not isinstance(func, (ast.Name, ast.Attribute)):
                        continue
                    target = resolver.resolve_dotted(func)
                    if not target or target == full or plain_data(target):
                        continue
                    if target.split('.', 1)[0] in TEXT_LIBRARIES:
                        continue
                    fields = set()
                    for argument in arguments:
                        fields |= self_fields(argument, fluent_fields)
                    if len(fields) >= 2:
                        self.found.append((full, rel, call.lineno))
                        break

    def join(self, records, types):
        for full, rel, line in self.found:
            if full not in types.all:
                continue
            add(types.all[full], 'builder', full, rel, line, [full])
