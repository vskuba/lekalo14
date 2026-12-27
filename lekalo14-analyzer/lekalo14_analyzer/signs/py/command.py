"""Command: objects with one run method, kept by an invoker and run later."""
import ast

from ...sign_groups import add
from ...signs_py import (abstract_decorated, is_abstract_method, method_parameters, nodes_of)


def call_name(call):
    func = call.func
    if isinstance(func, ast.Attribute):
        return func.attr
    if isinstance(func, ast.Name):
        return func.id
    return None


def receiver_name(call):
    func = call.func
    if not isinstance(func, ast.Attribute):
        return None
    value = func.value
    if isinstance(value, ast.Name):
        return value.id
    if isinstance(value, ast.Attribute) and isinstance(value.value, ast.Name):
        return value.value.id + '.' + value.attr
    return None


def expression_has(expr, field, linked, getters):
    if expr is None:
        return False
    if isinstance(expr, ast.Name):
        return expr.id in linked
    if isinstance(expr, ast.Attribute):
        if isinstance(expr.value, ast.Name) and expr.value.id == 'self' and expr.attr == field:
            return True
        return expression_has(expr.value, field, linked, getters)
    if isinstance(expr, ast.Call):
        name = call_name(expr)
        if name in getters:
            return True
        if name in ('list', 'tuple', 'sorted', 'reversed', 'iter', 'filter', 'map', 'sort'):
            return any(expression_has(one, field, linked, getters) for one in expr.args) \
                or any(expression_has(one.value, field, linked, getters) for one in expr.keywords)
        if isinstance(expr.func, ast.Attribute) and expr.func.attr in ('values', 'items'):
            return expression_has(expr.func.value, field, linked, getters)
        return False
    if isinstance(expr, ast.Subscript):
        return False  # taken by a key is no whole collection and no one-by-one take
    return any(expression_has(one, field, linked, getters) for one in ast.iter_child_nodes(expr))


def take_call(expr):
    """Whether an expression takes one item out of its collection: pop, popleft, get of a queue."""
    if isinstance(expr, ast.Call) and isinstance(expr.func, ast.Attribute):
        return expr.func.attr in ('pop', 'popleft', 'get_nowait') or (expr.func.attr == 'get' and not expr.args)
    return False


def in_loop(loop, node):
    """Whether a node sits in the body of a loop: all kept run in it, one after another."""
    return any(one is node for stmt in list(loop.body) + list(loop.orelse) for one in ast.walk(stmt))


def linked_names(method, field, getters):
    """Locals and loop targets in a method that come from its field: whole collection, one-by-one take, unpack."""
    linked = set()

    def bind(target, value):
        if isinstance(target, ast.Name):
            linked.add(target.id)
        elif isinstance(target, (ast.Tuple, ast.List)):
            linked.update(one.id for one in target.elts if isinstance(one, ast.Name))

    def value_from(expr):
        if take_call(expr):
            return expression_has(expr.func.value, field, linked, getters)
        return expression_has(expr, field, linked, getters)

    for _ in range(4):
        before = set(linked)
        for one in nodes_of(method.body):
            if isinstance(one, ast.Assign):
                targets = one.targets
                value = one.value
            elif isinstance(one, ast.AnnAssign):
                targets = [one.target]
                value = one.value
            else:
                continue
            if value is None:
                continue
            if value_from(value):
                for target in targets:
                    bind(target, value)
            elif isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id in linked:
                for target in targets:  # made from a taken element: its own object, like a popped command class
                    bind(target, value)
        for one in nodes_of(method.body):
            if isinstance(one, (ast.For, ast.AsyncFor)) and value_from(one.iter):
                bind(one.target, one.iter)
        if linked == before:
            break
    return linked


def getters_for(methods, field):
    getters = set()
    for _ in range(4):
        before = set(getters)
        for method in methods:
            if returns_field_element(method, field, getters):
                getters.add(method.name)
        if getters == before:
            break
    return getters


def returns_field_element(method, field, getters):
    """Whether a method returns the whole kept collection or its items, not an item picked by a key."""
    def direct(expr, linked):
        if expr is None:
            return False
        if isinstance(expr, ast.Name):
            return expr.id in linked
        if isinstance(expr, ast.Attribute):
            return isinstance(expr.value, ast.Name) and expr.value.id == 'self' and expr.attr == field
        if isinstance(expr, ast.Subscript):
            return False  # an item taken by a key is no whole collection
        if isinstance(expr, ast.Call):
            name = call_name(expr)
            if isinstance(expr.func, ast.Attribute) and expr.func.attr in ('values', 'items') \
                    and direct(expr.func.value, linked):
                return True
            if isinstance(expr.func, ast.Attribute) and expr.func.attr in (
                    'difference', 'union', 'intersection', 'symmetric_difference', 'copy') \
                    and direct(expr.func.value, linked):
                return True
            if name in getters:
                return True
            if name in ('list', 'set', 'tuple', 'sorted', 'reversed', 'iter') and expr.args:
                return direct(expr.args[0], linked)
        if isinstance(expr, (ast.SetComp, ast.ListComp, ast.GeneratorExp, ast.DictComp)):
            return any(direct(one.iter, linked) for one in expr.generators)
        return False

    linked = set()
    for _ in range(4):
        before = set(linked)
        for one in nodes_of(method.body):
            if isinstance(one, ast.Assign):
                targets = one.targets
                value = one.value
            elif isinstance(one, ast.AnnAssign):
                targets = [one.target]
                value = one.value
            else:
                continue
            if direct(value, linked):
                for target in targets:
                    if isinstance(target, ast.Name):
                        linked.add(target.id)
        if linked == before:
            break
    return any(direct(one.value, linked)
               for one in nodes_of(method.body) if isinstance(one, ast.Return))


def stores_constructor_data(method):
    params = set(method_parameters(method)) - {'self'}
    if not params:
        return False
    for one in nodes_of(method.body):
        if isinstance(one, ast.Assign):
            targets = one.targets
        elif isinstance(one, ast.AnnAssign):
            targets = [one.target]
        else:
            continue
        for target in targets:
            if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name) \
                    and target.value.id == 'self' and isinstance(one.value, ast.Name) \
                    and one.value.id in params:
                return True
    return False


def abstract_methods(methods):
    return [one for one in methods if is_abstract_method(one) or abstract_decorated(one)]


def run_names(parent_methods):
    """The run method a parent lets its children fill in: one public abstract method, or a hook it calls on self."""
    own = {one.name for one in parent_methods}
    abstract = [one.name for one in abstract_methods(parent_methods) if not one.name.startswith('_')]
    names = abstract if len(abstract) == 1 else []
    for method in parent_methods:
        if method.name.startswith('__') and method.name.endswith('__'):
            continue  # a protocol method on self is no invoker of commands
        for one in nodes_of(method.body):
            if isinstance(one, ast.Call) and isinstance(one.func, ast.Attribute) \
                    and isinstance(one.func.value, ast.Name) and one.func.value.id == 'self' \
                    and one.func.attr not in own and not one.func.attr.startswith('_'):
                names.append(one.func.attr)
    return list(dict.fromkeys(names))


def stores_command(node):
    """Whether a statement stores a command object in a collection, not a tuple of data."""
    if isinstance(node, ast.Assign):
        targets = node.targets
        value = node.value
    elif isinstance(node, ast.AnnAssign):
        targets = [node.target]
        value = node.value
    else:
        return None
    if value is None or isinstance(value, (ast.Tuple, ast.List, ast.Dict, ast.Set, ast.Constant)):
        return None
    for target in targets:
        if isinstance(target, ast.Subscript):
            base = target.value
            if isinstance(base, ast.Attribute) and isinstance(base.value, ast.Name):
                return base.value.id, base.attr, value
            if isinstance(base, ast.Subscript) and isinstance(base.value, ast.Attribute) \
                    and isinstance(base.value.value, ast.Name):
                return base.value.value.id, base.value.attr, value
        if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
            return target.value.id, target.attr, value
    return None


def append_call(call):
    if isinstance(call.func, ast.Attribute) and call.func.attr in ('append', 'extend', 'add', 'insert', 'put'):
        value = call.args[-1] if call.args else None
        if value is not None and not isinstance(value, (ast.List, ast.Dict, ast.Set, ast.Constant)):
            if isinstance(call.func.value, ast.Attribute) and isinstance(call.func.value.value, ast.Name):
                return call.func.value.value.id, call.func.value.attr, value
    return None


def command_value(value, params, concrete, parent):
    """Whether a stored thing is a command: the object, a command class, or a tuple carrying one (docutils)."""
    if isinstance(value, ast.Name) and (value.id in params or value.id in concrete or value.id == parent):
        return True
    if isinstance(value, ast.Call):
        return call_name(value) in concrete or call_name(value) == parent
    if isinstance(value, ast.Tuple):
        return any(command_value(one, params, concrete, parent) for one in value.elts)
    return False


class Sign:
    """The Command sign of Python."""

    def __init__(self):
        self.classes = {}  # class -> (node, file, methods, own init data, collection fields)
        self.fields = {}
        self.stores = []  # (class, method, field, line, base, params, value)
        self.calls = []  # (class, method, name, line, receiver, call)

    def read(self, reader, tree, module, rel, resolver):
        for node, full in reader.classes:
            methods = [one for one in node.body if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))]
            init = next((one for one in methods if one.name == '__init__'), None)
            own = bool(init and stores_constructor_data(init))
            fields = {name for name, info in reader.class_fields.get(full, {}).items() if info[2]}
            for method in methods:
                for one in nodes_of(method.body):
                    if isinstance(one, ast.Assign):
                        targets = one.targets
                        value = one.value
                    elif isinstance(one, ast.AnnAssign):
                        targets = [one.target]
                        value = one.value
                    else:
                        continue
                    if not isinstance(value, (ast.List, ast.Dict, ast.Set)) \
                            and not (isinstance(value, ast.Call) and isinstance(value.func, ast.Name)
                                     and value.func.id in ('list', 'dict', 'set', 'deque', 'defaultdict')):
                        continue
                    for target in targets:
                        if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name) \
                                and target.value.id == 'self':
                            fields.add(target.attr)
            self.classes[full] = (node, rel, methods, own, fields)
            self.fields[full] = fields
            for method in methods:
                params = set(method_parameters(method))
                for one in nodes_of(method.body):
                    store = stores_command(one) if isinstance(one, (ast.Assign, ast.AnnAssign)) else None
                    if store is not None:
                        self.stores.append((full, method.name, store[1], one.lineno, store[0], params, store[2]))
                    if isinstance(one, ast.Call):
                        append = append_call(one)
                        if append is not None and append[1]:
                            self.stores.append((full, method.name, append[1], one.lineno, append[0], params, append[2]))
                        name = call_name(one)
                        receiver = receiver_name(one)
                        if name and receiver:
                            self.calls.append((full, method.name, name, one.lineno, receiver, one))

    def join(self, records, types):
        families = []
        for parent in sorted(self.classes):
            if parent not in types.all:
                continue
            parent_node, _, parent_methods, parent_own, parent_fields = self.classes[parent]
            for run in run_names(parent_methods):
                children = []
                for child in types.below(parent):
                    if child == parent or child not in self.classes:
                        continue
                    child_node, _, child_methods, child_own, child_fields = self.classes[child]
                    if any(is_abstract_method(one) or abstract_decorated(one) for one in child_methods):
                        continue
                    if not any(one.name == run for one in child_methods):
                        continue
                    inherited = any(one in self.classes and self.classes[one][3] for one in types.above(child))
                    if not (child_own or parent_own or inherited):
                        continue
                    children.append(child)
                if len(children) < 2:
                    continue
                families.append((parent, run, children))

        for parent, run, children in families:
            concrete = set(children)
            invokers = []
            for invoker in sorted(self.classes):
                if invoker in concrete or invoker == parent:
                    continue
                fields = self.fields.get(invoker, set())
                if not fields:
                    continue
                invoker_methods = self.classes[invoker][2]
                calls = [one for one in self.calls if one[0] == invoker and one[2] == run
                         and one[4] not in ('self',) and not one[4].startswith('self.')]
                if not calls:
                    continue
                for field in fields:
                    getters = getters_for(invoker_methods, field)
                    storage = []
                    for one in self.stores:
                        if one[2] != field or one[0] != invoker or one[4] != 'self':
                            continue
                        value = one[6]
                        if getters:
                            storage.append(one)
                        elif command_value(value, one[5], concrete, parent):
                            storage.append(one)
                    # A command class may write into the invoker's collection (SQLAlchemy _PostSortRec).
                    storage += [one for one in self.stores if one[2] == field
                                and (one[0] in concrete or one[0] == parent) and one[4] in one[5]]
                    if not storage:
                        continue
                    # The run must happen in a loop over the kept things, or after taking one out:
                    # a method that gets an item by a key and calls it once serves that one object for ever.
                    # And the answer must go unused: a call whose result is collected renders, not runs.
                    by_method = {}
                    for method in invoker_methods:
                        linked = linked_names(method, field, getters)
                        takers = set()
                        for one in nodes_of(method.body):
                            if isinstance(one, (ast.Assign, ast.AnnAssign)) and take_call(one.value):
                                targets = one.targets if isinstance(one, ast.Assign) else [one.target]
                                takers.update(t.id for t in targets if isinstance(t, ast.Name))
                        loops = [one for one in nodes_of(method.body)
                                 if isinstance(one, (ast.For, ast.AsyncFor, ast.While))]
                        fired = set()
                        for one in nodes_of(method.body):
                            if isinstance(one, ast.Expr):
                                answer = one.value
                                while isinstance(answer, ast.Await):
                                    answer = answer.value
                                if isinstance(answer, ast.Call):
                                    fired.add(answer)
                        by_method[method.name] = (linked, takers, loops, fired)
                    for call in calls:
                        linked, takers, loops, fired = by_method.get(call[1], (set(), set(), [], set()))
                        if call[4] not in linked or call[5] not in fired:
                            continue
                        if call[4] not in takers and not any(in_loop(one, call[5]) for one in loops):
                            continue
                        if any(call[1] != store[1] for store in storage):
                            invokers.append(invoker)
                            break
                    if invoker in invokers:
                        break
                if invoker in invokers:
                    continue
            if not invokers:
                continue
            parts = {parent, *concrete, *invokers}
            parent_methods = self.classes[parent][2]
            line = parent_methods[0].lineno if parent_methods else self.classes[parent][0].lineno
            add(types.all[parent], 'command', parent, types.all[parent]['file'], line, parts)
