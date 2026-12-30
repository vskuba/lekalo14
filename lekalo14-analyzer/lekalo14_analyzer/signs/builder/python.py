"""Builder: a class fills its own fields step by step, each step gives the builder back, and a method makes another object from them."""
import ast

from ...sign_groups import add
from ...signs_py import (annotation_info, body_statements, class_made, method_parameters, nodes_of,
                         own_property, parsed_annotation, plain_data, type_params)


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


def derived_locals(method):
    """Local names that get a value from a method parameter, directly or through one another."""
    params = set(method_parameters(method))
    if not params:
        return set()
    derived = set()
    changed = True
    while changed:
        changed = False
        for one in nodes_of(method.body):
            target = None
            value = None
            if isinstance(one, ast.Assign) and len(one.targets) == 1 and isinstance(one.targets[0], ast.Name):
                target, value = one.targets[0].id, one.value
            elif isinstance(one, ast.AnnAssign) and isinstance(one.target, ast.Name):
                target, value = one.target.id, one.value
            if target is None or value is None or target in derived:
                continue
            if any(isinstance(node, ast.Name) and node.id in params | derived for node in ast.walk(value)):
                derived.add(target)
                changed = True
    return derived


def new_value_call(method, full, resolver):
    """The call that returns a new object of the same class with a value from the method's parameters."""
    params = set(method_parameters(method))
    if not params:
        return None
    derived = derived_locals(method)
    for one in reversed([node for node in nodes_of(method.body) if isinstance(node, ast.Return) and node.value]):
        if not isinstance(one.value, ast.Call):
            continue
        func = one.value.func
        if not isinstance(func, (ast.Name, ast.Attribute)):
            continue
        if resolver.resolve_dotted(func) != full:
            continue
        for argument in list(one.value.args) + [kw.value for kw in one.value.keywords]:
            if any(isinstance(node, ast.Name) and node.id in params | derived for node in ast.walk(argument)):
                return one.value
    return None


def text_annotation(node):
    node = parsed_annotation(node)
    if node is None:
        return False
    if isinstance(node, ast.Name):
        return node.id in ('str', 'bytes')
    if isinstance(node, ast.Attribute):
        return node.attr in ('str', 'bytes')
    if isinstance(node, ast.Subscript) and getattr(node.value, 'id', '') in ('Optional', 'Union', 'Annotated'):
        inner = node.slice
        return any(text_annotation(one) for one in (inner.elts if isinstance(inner, ast.Tuple) else [inner]))
    if isinstance(node, ast.BinOp):
        return text_annotation(node.left) or text_annotation(node.right)
    return False


def declared_class(method, full, resolver, params):
    """The class a method says it makes: its return annotation names one, not text, plain data or a type variable."""
    base, _, _ = annotation_info(method.returns, resolver)
    if not base:
        return None
    if plain_data(base) or base in params or base == full:
        return None
    if not base.rsplit('.', 1)[-1].lstrip('_')[:1].isupper():
        return None
    return base


def returns_text(method):
    if text_annotation(method.returns):
        return True
    for one in nodes_of(method.body):
        if not isinstance(one, ast.Return) or one.value is None:
            continue
        value = one.value
        if isinstance(value, (ast.Constant, ast.JoinedStr)) and isinstance(getattr(value, 'value', ''), str):
            return True
        if isinstance(value, ast.JoinedStr):
            return True
        if isinstance(value, ast.Call) and isinstance(value.func, (ast.Name, ast.Attribute)):
            name = value.func.id if isinstance(value.func, ast.Name) else value.func.attr
            if name in ('str', 'repr', 'format'):
                return True
    return False


def ends_in_text(methods):
    for method in methods:
        if method.name in ('__init__', '__repr__'):
            continue
        if method.name == '__str__' or not method.name.startswith('_'):
            if returns_text(method):
                return True
    return False


class Sign:
    """The Builder sign of Python."""

    def __init__(self):
        self.found = []  # (class, file, line)

    def read(self, reader, tree, module, rel, resolver):
        params = type_params(tree, module, resolver)
        for node, full in reader.classes:
            methods = [one for one in node.body if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))]
            if ends_in_text(methods):
                continue
            all_fields = set(reader.class_fields.get(full, {}))
            for method in methods:
                all_fields |= filled_fields(method)
            steps = set()
            step_fields = set()
            for method in methods:
                if method.name == '__init__' or method.name.startswith('_'):
                    continue
                if returns_self(method):
                    fields = filled_fields(method)
                    if fields:
                        steps.add(method.name)
                        step_fields |= fields
                        all_fields |= fields
            for method in methods:
                if method.name == '__init__' or method.name.startswith('_') or method.name in steps:
                    continue
                call = new_value_call(method, full, resolver)
                if call is None:
                    continue
                fields = set()
                for argument in list(call.args) + [kw.value for kw in call.keywords]:
                    fields |= self_fields(argument, all_fields)
                if fields:
                    steps.add(method.name)
                    step_fields |= fields
            if len(steps) < 3:
                continue
            for method in methods:
                if method.name in steps or method.name == '__init__':
                    continue
                if text_annotation(method.returns):
                    continue
                for call, arguments in calls_in(method):
                    func = call.func
                    if not isinstance(func, (ast.Name, ast.Attribute)):
                        continue
                    target = resolver.resolve_dotted(func)
                    if not target or target == full or plain_data(target):
                        continue
                    if not (class_made(call, resolver)
                            or declared_class(method, full, resolver, params)):
                        continue  # a text or a plain answer is no new object of a class
                    fields = set()
                    for argument in arguments:
                        if isinstance(argument, ast.Name) and argument.id == 'self':
                            fields |= step_fields
                        else:
                            fields |= self_fields(argument, step_fields)
                    if len(fields) >= 2:
                        self.found.append((full, rel, call.lineno))
                        break

    def join(self, records, types):
        seen = set()
        for full, rel, line in self.found:
            if full in seen or full not in types.all:
                continue
            seen.add(full)
            add(types.all[full], 'builder', full, rel, line, [full])


SIGN = Sign
