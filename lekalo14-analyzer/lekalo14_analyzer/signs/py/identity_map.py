"""Identity Map: one loaded object per id, kept in the class's own map."""
import ast

from ...sign_groups import add
from ...signs_py import method_parameters, nodes_of, own_property

READ_CALLS = ('get', 'load', 'loads', 'fetch', 'query', 'find', 'select', 'retrieve', 'lookup', 'read', 'open')
MAKE_CALLS = ('create', 'make', 'build', 'new')
PLAIN_WORDS = ('meta', 'data', 'result', 'value', 'config', 'settings', 'options', 'state', 'info', 'count',
               'ids', 'names', 'keys', 'list', 'dict', 'text', 'body', 'content', 'cache_key')


def load_name(name):
    """A call that gives the object for an id: it reads a store or makes the object of its class."""
    core = name.lstrip('_')
    if core[:1].isupper():
        return True  # a constructor of the object answers for the id
    low = core.lower()
    return any(low.startswith(one) for one in READ_CALLS + MAKE_CALLS)


def root_field(node):
    """The self.field at the root of a map access, including calls such as self._cache.setdefault(...)."""
    while True:
        if isinstance(node, ast.Subscript):
            node = node.value
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            node = node.func.value
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ('setdefault', 'get'):
            return None
        else:
            return own_property(node)


def call_name(call):
    func = call.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def is_map_get(call):
    return isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == 'get' \
        and root_field(call.func.value) is not None


def key_uses_param(node, params, locals_, seen=None):
    names = {one.id for one in ast.walk(node) if isinstance(one, ast.Name)}
    if names & params:
        return True
    for name in names:
        if name in (seen or ()):
            continue
        assigned = locals_.get(name)
        if assigned is not None and key_uses_param(assigned, params, locals_, (seen or set()) | {name}):
            return True
    return False


def plain_key(node, seeds, locals_, depth=0):
    """The key is an id itself, plain or through one conversion; not text joined of several.

    A local assigned the plain key counts as the key itself; a call of one argument is one conversion;
    a tuple, a joined string or a call of several key parts is no id."""
    if depth > 3:
        return False
    if isinstance(node, ast.Name):
        if node.id in seeds:
            return True
        assigned = locals_.get(node.id)
        return assigned is not None and plain_key(assigned, seeds, locals_, depth + 1)
    if isinstance(node, ast.Attribute):
        return plain_key(node.value, seeds, locals_, depth + 1)
    if isinstance(node, ast.Call):
        args = [one for one in node.args if not isinstance(one, ast.Starred)]
        return len(args) == 1 and plain_key(args[0], seeds, locals_, depth + 1) and not node.keywords
    return False


def assignments(nodes):
    local = {}
    for one in nodes:
        if isinstance(one, ast.Assign):
            for target in one.targets:
                if isinstance(target, ast.Name):
                    local[target.id] = one.value
        elif isinstance(one, ast.AnnAssign) and isinstance(one.target, ast.Name):
            local[one.target.id] = one.value
    return local


def returns_plain(method):
    """All returns of a helper are literals or collections of plain data."""
    returns = [one.value for one in ast.walk(method) if isinstance(one, ast.Return)]
    if not returns:
        return False
    for value in returns:
        if value is None or isinstance(value, (ast.Constant, ast.List, ast.Tuple, ast.Set, ast.Dict)):
            continue
        if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id in (
                'bool', 'bytes', 'dict', 'float', 'int', 'list', 'set', 'str', 'tuple'):
            continue
        return False
    return True


class Sign:
    """The Identity Map sign of Python."""

    def __init__(self):
        self.found = []  # (class, method, file, line, map field)

    def read(self, reader, tree, module, rel, resolver):
        for node, full in reader.classes:
            methods = {one.name: one for one in node.body if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))}
            for method in methods.values():
                params = set(method_parameters(method))
                if not params:
                    continue
                nodes = list(nodes_of(method.body))
                local = assignments(nodes)
                # A lookup in the class's own map: self.map[key] or self.map.get(key).
                lookups = []
                for one in nodes:
                    if isinstance(one, ast.Subscript) and root_field(one) is not None:
                        field = root_field(one)
                        if key_uses_param(one.slice, params, local) and plain_key(one.slice, params, local):
                            lookups.append((one.lineno, field, one.slice))
                    elif is_map_get(one) and one.args:
                        field = root_field(one.func.value)
                        if key_uses_param(one.args[0], params, local) and plain_key(one.args[0], params, local):
                            lookups.append((one.lineno, field, one.args[0]))
                if not lookups:
                    continue
                for lookup_line, field, key in lookups:
                    # Names that hold the id for this lookup: the key's names and one-conversion locals.
                    keyish = {one.id for one in ast.walk(key) if isinstance(one, ast.Name)}
                    for _ in range(3):
                        grown = set(keyish)
                        for name, value in local.items():
                            if plain_key(value, keyish, local):
                                grown.add(name)
                        if grown == keyish:
                            break
                        keyish = grown
                    # A call that reads or makes the object for an id, not the map itself.
                    loads = []
                    for one in nodes:
                        if not isinstance(one, ast.Call):
                            continue
                        name = call_name(one)
                        if not name or name in ('dict', 'list', 'set', 'tuple', 'str', 'int', 'bytes', 'bool',
                                                'float', 'frozenset', 'format', 'type'):
                            continue
                        if is_map_get(one):
                            continue
                        if not load_name(name):
                            continue  # a helper that mixes or computes the value is no load for an id
                        if isinstance(one.func, ast.Attribute) and root_field(one.func.value) is not None:
                            continue
                        if any(word in name.lower() for word in PLAIN_WORDS):
                            continue
                        if isinstance(one.func, ast.Attribute) and isinstance(one.func.value, ast.Name) \
                                and one.func.value.id == 'self' and one.func.attr in methods \
                                and returns_plain(methods[one.func.attr]):
                            continue
                        # the load takes the id itself, plain or after one conversion, not a value mixed with it
                        given = [one2 for one2 in one.args if isinstance(one2, ast.Name)] \
                            + [kw.value for kw in one.keywords if isinstance(kw.value, ast.Name)]
                        if not any(one2.id in keyish for one2 in given):
                            continue
                        if one.lineno <= lookup_line:
                            continue
                        loads.append((one.lineno, one, name))
                    if not loads:
                        continue
                    # The loaded object is assigned to a local, possibly in the same line it is kept.
                    loaded = []
                    for line, call, name in loads:
                        target = None
                        for one in nodes:
                            if isinstance(one, ast.Assign) and one.value is call:
                                target = next((t.id for t in one.targets if isinstance(t, ast.Name)), target)
                                if isinstance(one.targets[-1], ast.Subscript) \
                                        and root_field(one.targets[-1]) == field:
                                    loaded.append((one.lineno, call, name, target or 'item', one.targets[-1]))
                                    continue
                            elif isinstance(one, ast.AnnAssign) and one.value is call \
                                    and isinstance(one.target, ast.Name):
                                target = one.target.id
                        if target is not None and not any(one[0] == line and one[2] == name for one in loaded):
                            loaded.append((line, call, name, target, None))
                    if not loaded:
                        continue
                    # Store under the same id the very object that was loaded: directly, chained in one line,
                    # or through a helper of this class.
                    stores = []
                    load_calls = {id(one) for _, one, _ in loads}
                    for one in nodes:
                        if isinstance(one, ast.Assign) and any(isinstance(t, ast.Subscript)
                                                               and root_field(t) == field
                                                               and ast.dump(t.slice) == ast.dump(key)
                                                               for t in one.targets):
                            store_target = next(t for t in one.targets
                                                if isinstance(t, ast.Subscript) and ast.dump(t.slice) == ast.dump(key))
                            kept = one.value
                            if isinstance(kept, ast.Name) and kept.id in {one2[3] for one2 in loaded} \
                                    or id(kept) in load_calls:
                                stores.append((one.lineno, store_target.slice, kept))
                    for line, call, name, target, chained in loaded:
                        if chained is not None and (line, key, call) not in stores:
                            stores.append((line, key, call))
                    for line, call, name, target, chained in loaded:
                        for one in nodes:
                            if not isinstance(one, ast.Call) or not isinstance(one.func, ast.Attribute):
                                continue
                            if not (isinstance(one.func.value, ast.Name) and one.func.value.id == 'self'):
                                continue
                            helper = methods.get(one.func.attr)
                            if helper is None:
                                continue
                            if not any(isinstance(arg, ast.Name) and arg.id == target for arg in one.args):
                                continue
                            helper_nodes = list(nodes_of(helper.body))
                            helper_store = False
                            for sub in helper_nodes:
                                if isinstance(sub, ast.Assign) and len(sub.targets) == 1 \
                                        and isinstance(sub.targets[0], ast.Subscript) \
                                        and root_field(sub.targets[0]) == field:
                                    helper_key = sub.targets[0].slice
                                    if isinstance(helper_key, ast.Attribute) and helper_key.attr in ('id', 'pk') \
                                            and isinstance(helper_key.value, ast.Name) and helper_key.value.id == target:
                                        helper_store = True
                            if helper_store and any(
                                    isinstance(kw.value, ast.Name) and isinstance(key, ast.Name)
                                    and kw.value.id == key.id
                                    or isinstance(kw.value, ast.Constant) and isinstance(key, ast.Constant)
                                    and kw.value.value == key.value
                                    for kw in call.keywords if kw.arg in ('id', 'pk')):
                                stores.append((one.lineno, key, one))
                    if not stores:
                        continue
                    store_line = min(line for line, _, _ in stores)
                    targets = {one[3] for one in loaded}

                    def gives(expr):
                        if isinstance(expr, ast.Name):
                            return expr.id in targets
                        if isinstance(expr, (ast.Tuple, ast.List)):
                            return any(gives(one) for one in expr.elts)
                        return False

                    returns = [one for one in nodes if isinstance(one, ast.Return) and one.value is not None
                               and one.lineno > store_line]
                    if not any(gives(one.value) or own_property(one.value) == field for one in returns):
                        continue
                    if (full, method.name) not in {(one[0], one[1]) for one in self.found}:
                        self.found.append((full, method.name, rel, method.lineno, field))

    def join(self, records, types):
        for full, method, rel, line, field in self.found:
            if full not in types.all:
                continue
            add(types.all[full], 'identity_map', full + '::' + method, rel, line, {full})
