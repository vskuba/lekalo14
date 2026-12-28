"""Template Method: a ready method of a parent calls steps that only its children fill in."""
import ast

from ...sign_groups import add
from ...signs_py import body_statements, class_made, is_abstract_method, nodes_of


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


def new_call(node, resolver, methods=None):
    """A call that makes an object: a capitalised constructor, or a method of the class that makes one kind."""
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    if isinstance(func, ast.Name):
        return func.id[:1].isupper()
    if isinstance(func, ast.Attribute):
        return func.attr[:1].isupper() or class_made(node, resolver, methods) is not None
    return False


def kind_of(method, resolver, methods=None):
    """A step that only returns a constant or a new object is not a template step of its own."""
    body = body_statements(method.body)
    if not body:
        return 'normal'
    returns = [one.value for one in nodes_of(method.body) if isinstance(one, ast.Return)]
    if returns and all(value is not None and isinstance(value, ast.Call)
                       and isinstance(value.func, (ast.Name, ast.Attribute))
                       and (resolver.resolve_dotted(value.func) or new_call(value, resolver, methods))
                       for value in returns):
        made = {id(value) for value in returns}
        work = False
        for one in nodes_of(method.body):
            if not isinstance(one, ast.Call) or id(one) in made:
                continue
            func = one.func
            if isinstance(func, ast.Name) and func.id[:1].islower() and not resolver.resolve_dotted(func):
                continue  # a call of a plain helper of the language, not work of its own
            work = True
            break
        if not work:
            return 'new_object'
    if len(body) == 1 and isinstance(body[0], ast.Return) and body[0].value is not None and literal(body[0].value):
        return 'constant'
    return 'normal'


def own_statements(method, steps):
    """What the skeleton does beside asking its steps: a statement that is more than a call of a step, or a call
    whose arguments are worked out first."""
    def asks(value):
        while isinstance(value, (ast.Subscript, ast.Await, ast.YieldFrom, ast.Attribute)):
            value = value.value
        return isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute) \
            and isinstance(value.func.value, ast.Name) and value.func.value.id == 'self' and value.func.attr in steps \
            and not any(isinstance(one, ast.Call) for given in value.args + value.keywords for one in ast.walk(given))

    for one in body_statements(method.body):
        if isinstance(one, (ast.Return, ast.Expr, ast.Assign, ast.AnnAssign)) \
                and (one.value is None or asks(one.value) or literal(one.value)):
            continue
        return True
    return False


class Sign:
    """The Template Method sign of Python."""

    def __init__(self):
        self.methods = {}  # class -> method -> {'abstract': bool, 'kind': str}
        self.templates = {}  # parent -> [(method name, [(line, called step)], has own statements)]

    def read(self, reader, tree, module, rel, resolver):
        for node, full in reader.classes:
            methods = [one for one in node.body if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))]
            by_name = {one.name: one for one in methods}
            facts = self.methods.setdefault(full, {})
            abstract = set()
            for method in methods:
                is_abstract = is_abstract_method(method)
                facts[method.name] = {'abstract': is_abstract,
                                      'kind': 'abstract' if is_abstract else kind_of(method, resolver, by_name)}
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
                    self.templates.setdefault(full, []).append((method.name, calls, own_statements(method, abstract)))

    def join(self, records, types):
        for parent, templates in sorted(self.templates.items()):
            if parent not in types.all:
                continue
            choices = []
            for method_name, calls, own in templates:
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
                # one step alone, handed on in one line, is another name for the step: there is no order to keep
                if qualifying and (own or len({name for _, name in calls}) >= 2):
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
