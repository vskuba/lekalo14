"""Adapter: a class answers for an interface of this project and hands the work to one kept object of a library."""
import ast

from ...sign_groups import add
from ...signs_py import (decorator_names_of, function_type, is_abstract_method, last_name, nodes_of, own_property,
                         parsed_annotation, plain_data)

PLAIN_WORK = {'Lock', 'RLock', 'Event', 'Condition', 'Semaphore', 'BoundedSemaphore', 'Barrier', 'Timer',
              'deque', 'Path', 'PurePath', 'PosixPath', 'WindowsPath', 'datetime', 'date', 'time', 'timedelta',
              'Logger', 'Pattern', 'Match'}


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


def answer_names(expr):
    return {one.id for one in ast.walk(expr) if isinstance(one, ast.Name)}


def answer_expressions(method):
    """The expressions the method returns or yields, and the ones that feed them (changed in form or not)."""
    roots = []
    needed = set()
    for one in nodes_of(method.body):
        if isinstance(one, (ast.Return, ast.Yield, ast.YieldFrom)) and one.value is not None:
            roots.append(one.value)
            needed |= answer_names(one.value)
    changed = True
    while changed:
        changed = False
        for one in nodes_of(method.body):
            if isinstance(one, ast.Assign):
                targets, value = one.targets, one.value
            elif isinstance(one, ast.AnnAssign):
                targets, value = [one.target], one.value
            else:
                continue
            if value is None or any(value is root for root in roots):
                continue
            if any(isinstance(target, ast.Name) and target.id in needed for target in targets):
                roots.append(value)
                needed |= answer_names(value)
                changed = True
        for one in nodes_of(method.body):
            if not isinstance(one, (ast.For, ast.AsyncFor)):
                continue
            target = one.target
            names = {target.id} if isinstance(target, ast.Name) else \
                {part.id for part in target.elts if isinstance(part, ast.Name)} \
                if isinstance(target, (ast.Tuple, ast.List)) else set()
            if names & needed and not any(one.iter is root for root in roots):
                roots.append(one.iter)
                needed |= answer_names(one.iter)
                changed = True
    return roots


def in_answer(call, roots):
    return any(one is call for root in roots for one in ast.walk(root))


def whole_work(method, call, parents):
    """The call is the only work of the method: what the kept object does is the whole method."""
    node = call
    while isinstance(parents.get(node), ast.Await) and parents[node].value is node:
        node = parents[node]
    stmt = parents.get(node)
    if not (isinstance(stmt, ast.Expr) and stmt.value is node):
        return False
    for one in method.body:
        if one is stmt or isinstance(one, ast.Pass):
            continue
        if isinstance(one, ast.Expr) and isinstance(one.value, ast.Constant) \
                and isinstance(one.value.value, str):
            continue  # a docstring
        return False
    return True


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


def callable_annotation(node, resolver):
    """Whether a type expression names a function or another callable, not an object of a class."""
    node = parsed_annotation(node)
    if node is None:
        return False
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return callable_annotation(node.left, resolver) or callable_annotation(node.right, resolver)
    if isinstance(node, ast.Subscript):
        return last_name(node.value) in ('Callable', 'FunctionType', 'MethodType') \
            or (isinstance(node.value, (ast.Name, ast.Attribute))
                and function_type(resolver.resolve_dotted(node.value) or ''))
    if isinstance(node, (ast.Name, ast.Attribute)):
        return function_type(resolver.resolve_dotted(node) or last_name(node))
    return False


def not_work(name):
    """Plain data and the standard helpers that do not stand for a foreign object of work."""
    if not name:
        return True
    if plain_data(name):
        return True
    return name.rsplit('.', 1)[-1] in PLAIN_WORK


def imported_class(resolver, node):
    """The class named by an imported class-like symbol in a call such as Parser.parse(...)."""
    if not isinstance(node, ast.Name):
        return None
    resolved = resolver.resolve_name(node.id)
    if not resolved:
        return None
    if node.id not in resolver.aliases:
        return None
    if resolved.rsplit('.', 1)[-1][:1].isupper():
        return resolved
    return None


def creator(method, class_name):
    """A class or static method whose work is only to create the adapter."""
    names = decorator_names_of(method)
    if 'classmethod' not in names and 'staticmethod' not in names:
        return False
    for node in nodes_of(method.body):
        if not isinstance(node, ast.Return) or node.value is None:
            continue
        if isinstance(node.value, ast.Call):
            func = node.value.func
            if isinstance(func, ast.Name) and (func.id == 'cls' or func.id == class_name.rsplit('.', 1)[-1]):
                return True
    return False


class Sign:
    """The Adapter sign of Python."""

    def __init__(self):
        self.abstract_methods = {}  # class -> abstract method names
        self.fields = {}  # class -> field -> (base class, item class, is a collection)
        self.field_assignments = {}  # class -> field -> class named by the value assigned to it
        self.delegations = {}  # class -> method -> field -> lines
        self.own_methods = {}  # class -> method -> method node
        self.callable_aliases = set()  # module-level names the project gives to a callable type

    def read(self, reader, tree, module, rel, resolver):
        for node in tree.body:
            if isinstance(node, ast.Assign):
                targets, value = node.targets, node.value
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                targets, value = [node.target], node.value
            else:
                continue
            if not callable_annotation(value, resolver):
                continue
            for target in targets:
                if isinstance(target, ast.Name):
                    self.callable_aliases.add(module + '.' + target.id if module else target.id)
        for node, full in reader.classes:
            methods = [one for one in node.body if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))]
            self.abstract_methods[full] = {one.name for one in methods if is_abstract_method(one)}
            fields = dict(reader.class_fields.get(full, {}))
            assigned = {}
            # A class method call such as Parser.parse(...) makes a foreign object of the imported class.
            # A value of this project assigned to a field wins over a library annotation (JSONEncoder over
            # ScrapyJSONEncoder); that is the object the class really keeps.
            for method in methods:
                for one in nodes_of(method.body):
                    if isinstance(one, ast.Assign):
                        targets, value = one.targets, one.value
                    elif isinstance(one, ast.AnnAssign):
                        targets, value = [one.target], one.value
                    else:
                        continue
                    for target in targets:
                        prop = own_property(target)
                        if not prop:
                            continue
                        if isinstance(value, ast.Call) and isinstance(value.func, (ast.Name, ast.Attribute)):
                            resolved = resolver.resolve_dotted(value.func)
                            if resolved:
                                assigned[prop] = resolved
                        if isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute):
                            base = imported_class(resolver, value.func.value)
                            if base is not None:
                                fields[prop] = (base, None, False)
            self.fields[full] = fields
            self.field_assignments[full] = assigned
            self.own_methods[full] = {one.name: one for one in methods}
            if not any(not (isinstance(base, ast.Name) and base.id == 'object') for base in node.bases):
                continue
            names = set(fields)
            found = {}
            for method in methods:
                nodes, parents = collect(method)
                aliases = alias_fields(nodes, names)
                roots = answer_expressions(method)
                for one in nodes:
                    if not isinstance(one, ast.Call):
                        continue
                    field = call_field(one, names, aliases)
                    if field is None:
                        continue
                    if ignored(one, parents):
                        if not whole_work(method, one, parents):
                            continue  # a helper inside own calculation, not the whole work of the method
                    elif not in_answer(one, roots):
                        continue  # the kept object is a helper here; its answer is not the method's answer
                    found.setdefault(method.name, {}).setdefault(field, []).append(one.lineno)
            if found:
                self.delegations[full] = found

    def not_work(self, name):
        if not_work(name):
            return True
        if name.split('.', 1)[0] == '_typeshed':
            return True  # a stub alias for a callable, not an object of a library
        return name in self.callable_aliases  # a function handed in under a name of the project

    def join(self, records, types):
        groups = {}
        project_last = {name.rsplit('.', 1)[-1] for name in types.all}
        for full, record in sorted(types.all.items()):
            if record['kind'] != 'class':
                continue
            fields = dict(self.fields.get(full, {}))
            for field, assigned in self.field_assignments.get(full, {}).items():
                if assigned in types.all and field in fields:
                    base, item, collection = fields[field]
                    if not collection:
                        fields[field] = (assigned, item, collection)
            foreign = []
            reject = False
            for field, info in fields.items():
                base, item, collection = info
                if collection:
                    if (base and not self.not_work(base) and base not in types.all) or \
                            (item and not self.not_work(item) and item not in types.all):
                        reject = True
                    continue
                if not base or self.not_work(base):
                    continue
                if base in types.all or base.rsplit('.', 1)[-1] in project_last:
                    continue  # a project object beside the foreign one is allowed
                if not base.rsplit('.', 1)[-1][:1].isupper():
                    continue
                foreign.append((field, base))
            if reject or len(foreign) != 1:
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
                own = self.own_methods.get(full, {})
                written = [name for name in interface_methods
                           if name in own and not creator(own[name], full)]
                if not written:
                    continue
                methods_ok = [method for method in written
                              if any(line for field in foreign_fields
                                     for line in delegations.get(method, {}).get(field, ()))]
                if not methods_ok:
                    continue
                if 2 * len(methods_ok) < len(written):
                    continue
                lines = [line for method in methods_ok for field in foreign_fields
                         for line in delegations.get(method, {}).get(field, ())]
                groups.setdefault(parent, []).append((full, record['file'], min(lines)))
        for parent, rows in groups.items():
            adapter, rel, line = rows[0]
            parts = {one[0] for one in rows}
            add(types.all[adapter], 'adapter', parent, rel, line, parts)
