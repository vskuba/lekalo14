"""Command: objects with one run method, kept by an invoker and run later."""
import ast

from ...sign_groups import add
from ...signs_py import (abstract_decorated, is_abstract_method, method_parameters, nodes_of)

RUN_NAMES = {'execute', 'run', 'handle', '__call__', 'apply'}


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
        if name in ('set', 'list', 'tuple', 'sorted', 'reversed', 'iter', 'filter', 'map',
                    'values', 'items', 'keys', 'get', 'sort'):
            return any(expression_has(one, field, linked, getters) for one in expr.args) \
                or any(expression_has(one.value, field, linked, getters) for one in expr.keywords)
        return False
    if isinstance(expr, ast.Subscript):
        return expression_has(expr.value, field, linked, getters) \
            or expression_has(expr.slice, field, linked, getters)
    return any(expression_has(one, field, linked, getters) for one in ast.iter_child_nodes(expr))


def linked_names(method, field, getters):
    """Locals and loop targets in a method that come from its field or a field getter."""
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
            if expression_has(value, field, linked, getters):
                for target in targets:
                    if isinstance(target, ast.Name):
                        linked.add(target.id)
        for one in nodes_of(method.body):
            if isinstance(one, (ast.For, ast.AsyncFor)) and expression_has(one.iter, field, linked, getters):
                if isinstance(one.target, ast.Name):
                    linked.add(one.target.id)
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
    """Whether a method returns an element of its field collection, not a new object."""
    def direct(expr, linked):
        if expr is None:
            return False
        if isinstance(expr, ast.Name):
            return expr.id in linked
        if isinstance(expr, ast.Attribute):
            return isinstance(expr.value, ast.Name) and expr.value.id == 'self' and expr.attr == field
        if isinstance(expr, ast.Subscript):
            return direct(expr.value, linked)
        if isinstance(expr, ast.Call):
            name = call_name(expr)
            if isinstance(expr.func, ast.Attribute) and expr.func.attr in ('values', 'items', 'keys', 'get') \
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


def parent_run(parent_methods):
    """The single run method of a parent, abstract or called by the parent itself."""
    abstract = abstract_methods(parent_methods)
    if len(abstract) == 1:
        name = abstract[0].name
        if name in RUN_NAMES or not name.startswith('_'):
            return name
        return None
    for one in abstract:
        if one.name in RUN_NAMES or one.name == 'apply':
            return one.name
    for method in parent_methods:
        if method.name in RUN_NAMES:
            return method.name
        for one in nodes_of(method.body):
            if isinstance(one, ast.Call) and isinstance(one.func, ast.Attribute) \
                    and isinstance(one.func.value, ast.Name) and one.func.value.id == 'self' \
                    and one.func.attr in RUN_NAMES:
                return one.func.attr
    return None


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
        if value is not None and not isinstance(value, (ast.Tuple, ast.List, ast.Dict, ast.Set, ast.Constant)):
            if isinstance(call.func.value, ast.Attribute) and isinstance(call.func.value.value, ast.Name):
                return call.func.value.value.id, call.func.value.attr, value
    return None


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
            run = parent_run(parent_methods)
            if not run:
                continue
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
                        elif isinstance(value, ast.Name) and value.id in one[5]:
                            storage.append(one)
                        elif isinstance(value, ast.Call) and (
                                call_name(value) in concrete or call_name(value) == parent
                                or (isinstance(value.func, ast.Name) and value.func.id in concrete)):
                            storage.append(one)
                    # A command class may write into the invoker's collection (SQLAlchemy _PostSortRec).
                    storage += [one for one in self.stores if one[2] == field
                                and (one[0] in concrete or one[0] == parent) and one[4] in one[5]]
                    if not storage:
                        continue
                    # Link method parameters through calls to self.<method>(...).
                    method_linked = {}
                    for method in invoker_methods:
                        linked = linked_names(method, field, getters)
                        for call in self.calls:
                            if call[0] == invoker and call[1] != method.name and call[4] == 'self' \
                                    and call[2] == method.name:
                                caller = next((m for m in invoker_methods if m.name == call[1]), None)
                                caller_linked = linked_names(caller, field, getters) if caller else set()
                                params = method_parameters(method)
                                for index, arg in enumerate(call[5].args):
                                    if index < len(params) and expression_has(arg, field, caller_linked, getters):
                                        linked.add(params[index])
                        method_linked[method.name] = linked
                    for call in calls:
                        linked = method_linked.get(call[1], set())
                        if call[4] in linked and any(call[1] != store[1] for store in storage):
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
