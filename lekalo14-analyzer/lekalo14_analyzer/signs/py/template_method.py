"""Template Method: a ready method of a parent calls steps that only its children fill in."""
import ast

from ...sign_groups import add
from ...signs_py import body_statements, is_abstract_method, nodes_of, own_property


def literal(node):
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, ast.UnaryOp):
        return literal(node.operand)
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return all(literal(one) for one in node.elts)
    if isinstance(node, ast.Dict):
        return all(literal(one) for one in node.keys if one is not None) and all(literal(one) for one in node.values)
    if isinstance(node, (ast.Name, ast.Attribute)):
        return True
    return False


def new_call(node):
    """A call that names a class: a capitalised name or a class held in a *_cls / *_class variable."""
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    if isinstance(func, ast.Name):
        return func.id.endswith(('_cls', '_class')) or func.id[:1].isupper()
    if isinstance(func, ast.Attribute):
        return func.attr[:1].isupper()
    return False


def kind_of(method, resolver):
    """A step that only returns a constant or a new object is not a template step of its own."""
    body = body_statements(method.body)
    if not body:
        return 'normal'
    if method.name.startswith(('create_', 'make_', 'get_new_')):
        returns = [one.value for one in ast.walk(method) if isinstance(one, ast.Return)]
        if returns and all(value is not None and (new_call(value) or (
                isinstance(value, ast.Call) and isinstance(value.func, (ast.Name, ast.Attribute))
                and resolver.resolve_dotted(value.func))) for value in returns):
            return 'new_object'
    if all(isinstance(one, ast.Return) and one.value is not None for one in body):
        if all(isinstance(one.value, ast.Call) and isinstance(one.value.func, (ast.Name, ast.Attribute))
               and (resolver.resolve_dotted(one.value.func) or new_call(one.value)) for one in body):
            return 'new_object'
        if len(body) == 1 and literal(body[0].value):
            return 'constant'
    return 'normal'


class Sign:
    """The Template Method sign of Python."""

    def __init__(self):
        self.methods = {}  # class -> method -> {'abstract': bool, 'kind': str}
        self.templates = {}  # parent -> [(method name, [(line, called step)])]

    def read(self, reader, tree, module, rel, resolver):
        for node, full in reader.classes:
            methods = [one for one in node.body if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))]
            facts = self.methods.setdefault(full, {})
            abstract = set()
            for method in methods:
                is_abstract = is_abstract_method(method)
                facts[method.name] = {'abstract': is_abstract, 'kind': 'abstract' if is_abstract else kind_of(method, resolver)}
                if is_abstract:
                    abstract.add(method.name)
            if not abstract:
                continue
            for method in methods:
                if method.name in abstract:
                    continue
                calls = []
                for one in sorted((child for child in nodes_of(method.body) if isinstance(child, ast.Call)),
                                  key=lambda child: (child.lineno, child.col_offset)):
                    if isinstance(one.func, ast.Attribute) and isinstance(one.func.value, ast.Name) \
                            and one.func.value.id == 'self' and one.func.attr in abstract:
                        calls.append((one.lineno, one.func.attr))
                if calls:
                    self.templates.setdefault(full, []).append((method.name, calls))

    def join(self, records, types):
        for parent, templates in sorted(self.templates.items()):
            if parent not in types.all:
                continue
            choices = []
            for method_name, calls in templates:
                qualifying = []
                for step in dict.fromkeys(name for _, name in calls):
                    children = []
                    for child in types.below(parent):
                        facts = self.methods.get(child, {}).get(step)
                        if facts and not facts['abstract']:
                            children.append((child, facts['kind']))
                    if len(children) < 2:
                        continue
                    if all(kind == 'new_object' for _, kind in children):
                        continue  # Factory Method already has a step that only makes an object
                    if all(kind == 'constant' for _, kind in children):
                        continue  # a getter of a constant is no template step
                    qualifying.append((step, [child for child, _ in children]))
                if qualifying:
                    choices.append((len(qualifying), method_name, calls, qualifying))
            if not choices:
                continue
            _, method_name, calls, qualifying = max(choices, key=lambda one: one[0])
            steps = {step for step, _ in qualifying}
            line = next((line for line, step in calls if step in steps), calls[0][0])
            parts = {parent}
            for _, children in qualifying:
                parts.update(children)
            add(types.all[parent], 'template_method', parent + '::' + method_name,
                types.all[parent]['file'], line, parts)
