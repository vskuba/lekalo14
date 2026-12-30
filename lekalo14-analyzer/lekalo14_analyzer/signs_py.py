"""How design patterns look in the words of Python.

Every language has its own file of signs, read by its own reader. The answer is the same for all, so nothing after
the reader knows the language: a record gets `groups`, each {kind, name, file, line, parts}, where a part is the full name
of a class or a function.
"""
import ast

from .sign_groups import Types, join_one_class, one_name_per_class
from .signs import signs_of


def own_property(node):
    """The name in self.name, or None."""
    return node.attr if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == 'self' else None


def is_kept(node):
    """self.kept or self.kept[key]"""
    while isinstance(node, ast.Subscript):
        node = node.value
    return own_property(node) is not None


def way_of(steps, call):
    """What a method does with the call to the object it holds: decorator, proxy or chain_of_responsibility.

    Always passes it on: decorator. Refuses, or gives what it has kept: proxy. Does the work itself on some way and passes
    it on otherwise: chain of responsibility.
    """
    def holds(nodes):
        return any(one is call for node in nodes for one in ast.walk(node))

    def passes(nodes):
        return any(isinstance(one, ast.Call) and isinstance(one.func, ast.Attribute) and one.func.attr == call.func.attr
                   for node in nodes for one in ast.walk(node))

    for i, step in enumerate(steps):
        if isinstance(step, ast.If) and holds(step.body):
            keeps = any(isinstance(one, ast.Assign) and is_kept(one.targets[0]) and holds([one.value])
                        for node in step.body for one in ast.walk(node))
            # `if not self.work(x): next.send(x)` tries itself first; any other lone condition only lets the call through
            tried = isinstance(step.test, ast.UnaryOp) and isinstance(step.test.operand, ast.Call) and own_property(step.test.operand.func)
            alone = len(steps) == 1 and not step.orelse and not tried
            return 'proxy' if keeps or alone else 'decorator' if passes(step.orelse or steps[i + 1:]) else 'chain_of_responsibility'
        if holds([step]):
            return 'decorator'
        last = step.body[-1] if isinstance(step, ast.If) and not passes([step]) else None
        if isinstance(last, ast.Raise):
            return 'proxy'
        if isinstance(last, ast.Return):
            kept = last.value is None or isinstance(last.value, ast.Constant) or is_kept(last.value)
            return 'proxy' if kept else 'chain_of_responsibility'
    return 'decorator'


def given_objects(methods, resolver):
    """What __init__ takes and keeps: {property: class}, and the same for lists of objects."""
    create = next((one for one in methods if one.name == '__init__'), None)
    single, many = {}, {}
    if not create:
        return single, many
    types, lists = {}, {}
    for param in create.args.args + create.args.kwonlyargs:
        note = param.annotation
        if isinstance(note, ast.Constant) and isinstance(note.value, str):
            try:
                note = ast.parse(note.value, mode='eval').body
            except SyntaxError:
                continue
        if isinstance(note, ast.BinOp) and isinstance(note.right, ast.Constant):
            note = note.left  # Part | None
        into = types
        if isinstance(note, ast.Subscript):
            into = types if getattr(note.value, 'id', '') == 'Optional' else lists
            note = note.slice.elts[0] if isinstance(note.slice, ast.Tuple) else note.slice
        name = resolver.resolve_dotted(note) if isinstance(note, (ast.Name, ast.Attribute)) else None
        if name:
            into[param.arg] = name
    for one in ast.walk(create):
        if isinstance(one, ast.Assign) and own_property(one.targets[0]):
            source = one.value
            if isinstance(source, ast.Call) and getattr(source.func, 'id', '') in ('list', 'tuple') and source.args:
                source = source.args[0]
            if isinstance(source, ast.Name):
                for known, kept in ((types, single), (lists, many)):
                    if source.id in known:
                        kept[own_property(one.targets[0])] = known[source.id]
    return single, many


def forwards_of(methods, given):
    """{type held: [(call, what the method does with the call, method name, held property)]}: a method calls the held
    object by its own name. The wrapper signs decide what kind of wrapper that is."""
    forwards = {}
    for method in methods:
        for one in ast.walk(method):
            if isinstance(one, ast.Call) and isinstance(one.func, ast.Attribute):
                held = own_property(one.func.value)
                if one.func.attr == method.name and held in given:
                    forwards.setdefault(given[held], []).append((one, way_of(method.body, one), method.name, held))
    return forwards


def decided_kind(calls):
    """The kind of a wrapper from what its methods do with the calls to the held object."""
    ways = sorted({way for _, way, _, _ in calls})
    return 'decorator' if 'decorator' in ways else ways[0]




def last_name(node):
    """The last word of a name: Foo.Bar -> Bar, Foo[Bar] -> Foo."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Subscript):
        return last_name(node.value)
    return None


def annotation_info(node, resolver):
    """(base class, item class, is a collection) of a type annotation."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        try:
            node = ast.parse(node.value, mode='eval').body
        except SyntaxError:
            return None, None, False
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        for side in (node.left, node.right):
            info = annotation_info(side, resolver)
            if info[0] or info[1]:
                return info
        return None, None, False
    if isinstance(node, ast.Subscript):
        head = last_name(node.value)
        inner = node.slice
        if head in ('Optional', 'Union', 'Annotated'):
            for one in inner.elts if isinstance(inner, ast.Tuple) else [inner]:
                info = annotation_info(one, resolver)
                if info[0] or info[1]:
                    return info
            return None, None, False
        if head in ('list', 'List', 'tuple', 'Tuple', 'set', 'Set', 'frozenset', 'Sequence', 'Iterable', 'Collection',
                    'MutableSequence', 'Deque', 'deque'):
            first = next(iter(inner.elts), None) if isinstance(inner, ast.Tuple) else inner  # tuple[()] holds nothing
            return None, annotation_info(first, resolver)[0], True
        if head in ('dict', 'Dict', 'Mapping', 'MutableMapping', 'DefaultDict', 'OrderedDict', 'ChainMap'):
            elts = inner.elts if isinstance(inner, ast.Tuple) else [inner]
            value = elts[1] if len(elts) > 1 else elts[0]
            return None, annotation_info(value, resolver)[0], True
        base = resolver.resolve_dotted(node.value) if isinstance(node.value, (ast.Name, ast.Attribute)) else None
        return base, None, False
    if isinstance(node, (ast.Name, ast.Attribute)):
        return resolver.resolve_dotted(node), None, False
    if isinstance(node, (ast.Tuple, ast.List)):
        for one in node.elts:
            info = annotation_info(one, resolver)
            if info[0] or info[1]:
                return info
    return None, None, False


def fill_info(old, new):
    if old is None:
        return new
    if new is None:
        return old
    return old[0] or new[0], old[1] or new[1], old[2] or new[2]


FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def params_of(function):
    """The names of the parameters, those that can be handed by place first."""
    given = function.args
    return [one.arg for one in given.posonlyargs + given.args + given.kwonlyargs]


def method_parameters(method):
    """The parameters of a method or function, without self and cls."""
    args = method.args
    names = [one.arg for one in args.posonlyargs + args.args + args.kwonlyargs]
    if args.vararg is not None:
        names.append(args.vararg.arg)
    if args.kwarg is not None:
        names.append(args.kwarg.arg)
    return [one for one in names if one not in ('self', 'cls')]


def body_statements(body):
    """The statements of a body without a leading docstring."""
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
        return body[1:]
    return body


def own_nodes(node):
    """Nodes below one node, without entering nested functions, classes or lambdas."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        yield child
        yield from own_nodes(child)


def nodes_of(stmts):
    """The statements of a body and all nodes below them, without nested definitions."""
    for stmt in stmts:
        yield stmt
        yield from own_nodes(stmt)


def module_nodes(body):
    """Nodes of module and class bodies, without entering function bodies."""
    stack = list(reversed(body))
    while stack:
        node = stack.pop()
        yield node
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        stack.extend(reversed(list(ast.iter_child_nodes(node))))


def type_params(tree, module, resolver):
    """Full names of the module-level type variables: names of types that stand for nothing built here."""
    found = set()
    for node in module_nodes(tree.body):
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.AnnAssign):
            targets, value = [node.target], node.value
        else:
            continue
        if not isinstance(value, ast.Call):
            continue
        if last_name(value.func) not in ('TypeVar', 'ParamSpec', 'TypeVarTuple'):
            continue
        for target in targets:
            if isinstance(target, ast.Name):
                full = resolver.resolve_name(target.id) or (module + '.' + target.id if module else target.id)
                found.add(full)
    return found


def parsed_annotation(node):
    """A string annotation as a node; other nodes stay as they are."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        try:
            return ast.parse(node.value, mode='eval').body
        except SyntaxError:
            return None
    return node


def decorator_names_of(node):
    """The last names of the decorators of a function or class."""
    found = []
    for one in node.decorator_list:
        target = one.func if isinstance(one, ast.Call) else one
        name = last_name(target)
        if name:
            found.append(name)
    return found


def abstract_decorated(node):
    """A method marked abstract by its decorator."""
    return any(one in ('abstractmethod', 'abstractclassmethod', 'abstractstaticmethod', 'abstractproperty')
               for one in decorator_names_of(node))


def raises_not_implemented(method):
    """A method whose whole body only raises NotImplementedError."""
    body = body_statements(method.body)
    if len(body) != 1 or not isinstance(body[0], ast.Raise) or body[0].exc is None:
        return False
    exc = body[0].exc
    if isinstance(exc, ast.Call):
        exc = exc.func
    return last_name(exc) in ('NotImplementedError', 'NotImplemented')


def is_abstract_method(method):
    """A method that children have to fill in: marked abstract, or only raising NotImplementedError."""
    return abstract_decorated(method) or raises_not_implemented(method)


def function_type(name):
    """A type annotation that names a callable kept as a function."""
    if not name:
        return False
    full = name
    last = full.rsplit('.', 1)[-1]
    return (last in ('Callable', 'FunctionType', 'MethodType')
            or full in ('typing.Callable', 'collections.abc.Callable', 'types.FunctionType'))


def plain_data(name):
    """A scalar, a collection, a date, a logger, a path or another plain-data type; not an object of a class of work."""
    if not name:
        return True
    full = name
    last = full.rsplit('.', 1)[-1]
    root = full.split('.', 1)[0]
    if last in ('int', 'float', 'str', 'bool', 'bytes', 'bytearray', 'complex', 'None', 'NoneType', 'object',
                'Any', 'TypeVar', 'memoryview', 'Decimal', 'UUID', 'Path', 'PurePath', 'PosixPath', 'WindowsPath',
                'date', 'datetime', 'time', 'timedelta', 'tzinfo', 'Pattern', 'Match', 'Logger',
                'BytesIO', 'StringIO', 'TextIO', 'IO', 'BinaryIO', 'BufferedReader', 'BufferedWriter',
                'TextIOWrapper', 'FileIO', 'RawIOBase', 'BufferedIOBase', 'TextIOBase'):
        return True
    if root in ('builtins', 'typing', 'typing_extensions', 'collections', 'datetime', 'time', 'calendar', 'logging',
                'decimal', 'fractions', 'numbers', 'uuid', 'pathlib', 'io', '_io', 're', 'types', 'functools',
                'itertools', 'operator', 'enum', 'abc', 'weakref'):
        return True
    return False


def class_made(call, resolver, methods=None):
    """The class whose object a call makes, or None: Order(…), shop.Order(…), or self.make() that only makes one."""
    own = own_property(call.func)
    if own:
        method = (methods or {}).get(own)
        returns = [one.value for one in nodes_of(method.body) if isinstance(one, ast.Return)] if method else []
        kinds = {class_made(one, resolver) if isinstance(one, ast.Call) else None for one in returns}
        return kinds.pop() if len(kinds) == 1 else None
    name = resolver.resolve_dotted(call.func) or (call.func.id if isinstance(call.func, ast.Name) else None)
    if not name or not name.rsplit('.', 1)[-1].lstrip('_')[:1].isupper() or plain_data(name):
        return None
    return name


def classes_of(tree, module):
    """All classes of a module with their full names, in source order; nested classes and classes in functions included."""
    found = []

    def walk(node, prefix):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                local = prefix + '.' + child.name if prefix else child.name
                found.append((child, module + '.' + local if module else local))
                walk(child, local)
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                walk(child, prefix)
            else:
                walk(child, prefix)

    walk(tree, '')
    found.sort(key=lambda item: (item[0].lineno, item[0].col_offset))
    return found




class PythonSigns:
    """The facts of one file the signs need, and the joins that run after every sign."""

    def __init__(self):
        self.class_fields = {}  # class -> field -> (base class, item class, is a collection)
        self.class_params = {}  # class -> constructor parameter -> the same
        self.module_registries = {}  # module.name -> the same
        self.registries = {}  # the registries of the file being read, by bare name
        self.classes = []  # (node, full name) of the module being read
        self.signs = signs_of('python')

    def read(self, tree, module, rel, resolver):
        """What the classes of one file show; the signs read the same file last."""
        registries = self.read_registries(tree, module, resolver)
        self.registries = registries
        classes = [(node, module + '.' + node.name if module else node.name)
                   for node in tree.body if isinstance(node, ast.ClassDef)]
        for _ in range(2):  # a second look lets a field name the class declared later in the file
            for node, full in classes:
                self.class_fields[full], self.class_params[full] = self.fields_of(node, full, resolver, registries)
        self.classes = classes_of(tree, module)
        for sign in self.signs:
            sign.read(self, tree, module, rel, resolver)

    def read_registries(self, tree, module, resolver):
        """Module-level dicts and lists that keep objects, with the type of what they keep."""
        found = {}
        for node in tree.body:
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                info = annotation_info(node.annotation, resolver)
                if node.value is not None:
                    info = fill_info(info, self.value_info(node.value, resolver, {}, {}, '', found))
                if info[0] or info[1]:
                    found[node.target.id] = info
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        info = self.value_info(node.value, resolver, {}, {}, '', found)
                        if info[0] or info[1]:
                            found[target.id] = info
        for name, info in found.items():
            self.module_registries[module + '.' + name if module else name] = info
        return found

    def value_info(self, node, resolver, fields, params, class_name, registries):
        """(base class, item class, is a collection) of the type an expression has, as far as it is known."""
        if node is None:
            return None, None, False
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id == 'type' and node.args and isinstance(node.args[0], ast.Name) and node.args[0].id == 'self':
                return class_name, None, False
            if isinstance(func, ast.Attribute) and func.attr == '__class__' and isinstance(func.value, ast.Name) and func.value.id == 'self':
                return class_name, None, False
            if isinstance(func, (ast.Name, ast.Attribute)):
                resolved = resolver.resolve_dotted(func)
                if resolved in ('list', 'tuple', 'set') and node.args:
                    item = self.value_info(node.args[0], resolver, fields, params, class_name, registries)
                    return None, item[0] or item[1], True
                if resolved in ('dict',):
                    item = None
                    for arg in node.args:
                        info = self.value_info(arg, resolver, fields, params, class_name, registries)
                        item = item or info[0] or info[1]
                    for kw in node.keywords:
                        info = self.value_info(kw.value, resolver, fields, params, class_name, registries)
                        item = item or info[0] or info[1]
                    return None, item, True
                if resolved:
                    return resolved, None, False
            return None, None, False
        if isinstance(node, ast.Dict):
            item = None
            for value in node.values:
                info = self.value_info(value, resolver, fields, params, class_name, registries)
                item = item or info[0] or info[1]
            return (None, item, True) if item else (None, None, False)
        if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            item = None
            for value in node.elts:
                info = self.value_info(value, resolver, fields, params, class_name, registries)
                item = item or info[0] or info[1]
            return (None, item, True) if item else (None, None, False)
        if isinstance(node, ast.Name):
            if node.id in params:
                return params[node.id]
            if node.id == 'self':
                return class_name, None, False
            full = resolver.resolve_name(node.id)
            if full and full in self.module_registries:
                return self.module_registries[full]
            if node.id in registries:
                return registries[node.id]
            return None, None, False
        if isinstance(node, ast.Attribute):
            prop = own_property(node)
            if prop is not None and prop in fields:
                return fields[prop]
            info = self.value_info(node.value, resolver, fields, params, class_name, registries)
            if info[0]:
                return self.class_fields.get(info[0], {}).get(node.attr, (None, None, False))
            return None, None, False
        if isinstance(node, ast.Subscript):
            info = self.value_info(node.value, resolver, fields, params, class_name, registries)
            if info[1]:
                return info[1], None, False
            if info[0]:
                return info[0], None, False
            return None, None, False
        if isinstance(node, ast.IfExp):
            return fill_info(self.value_info(node.body, resolver, fields, params, class_name, registries),
                             self.value_info(node.orelse, resolver, fields, params, class_name, registries))
        return None, None, False

    def fields_of(self, node, class_name, resolver, registries):
        """The fields of a class, from annotations, the constructor and assignments in methods."""
        fields = {}
        params = {}

        def assignment(target, value, local):
            prop = own_property(target)
            if prop is not None:
                info = self.value_info(value, resolver, fields, local, class_name, registries)
                if info[0] or info[1]:
                    fields[prop] = fill_info(fields.get(prop), info)
            elif isinstance(target, ast.Subscript) and own_property(target.value):
                prop = own_property(target.value)
                info = self.value_info(value, resolver, fields, local, class_name, registries)
                if info[0]:
                    fields[prop] = fill_info(fields.get(prop), (None, info[0], True))

        for stmt in node.body:
            if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                info = annotation_info(stmt.annotation, resolver)
                if stmt.value is not None:
                    info = fill_info(info, self.value_info(stmt.value, resolver, fields, params, class_name, registries))
                fields[stmt.target.id] = info
            elif isinstance(stmt, ast.Assign):
                for target in stmt.targets:
                    if isinstance(target, ast.Name):
                        info = self.value_info(stmt.value, resolver, fields, params, class_name, registries)
                        if info[0] or info[1]:
                            fields[target.id] = fill_info(fields.get(target.id), info)
        for method in node.body:
            if not isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            local = dict(params)
            if method.name == '__init__':
                for param in method.args.args + method.args.kwonlyargs:
                    if param.arg == 'self':
                        continue
                    info = annotation_info(param.annotation, resolver)
                    if info[0] or info[1]:
                        params[param.arg] = info
                local = dict(params)
            else:
                for param in method.args.args + method.args.kwonlyargs:
                    if param.arg == 'self':
                        continue
                    info = annotation_info(param.annotation, resolver)
                    if info[0] or info[1]:
                        local[param.arg] = info
            for stmt in ast.walk(method):
                if isinstance(stmt, ast.AnnAssign):
                    prop = own_property(stmt.target)
                    if prop is not None:
                        info = annotation_info(stmt.annotation, resolver)
                        if stmt.value is not None:
                            info = fill_info(info, self.value_info(stmt.value, resolver, fields, local, class_name, registries))
                        fields[prop] = fill_info(fields.get(prop), info)
                    else:
                        assignment(stmt.target, stmt.value, local)
                elif isinstance(stmt, ast.Assign):
                    for target in stmt.targets:
                        assignment(target, stmt.value, local)
                elif (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call)
                      and isinstance(stmt.value.func, ast.Attribute) and stmt.value.args
                      and own_property(stmt.value.func.value)):
                    call = stmt.value
                    prop = own_property(call.func.value)
                    if call.func.attr == 'extend':
                        info = self.value_info(call.args[0], resolver, fields, local, class_name, registries)
                        if info[1]:
                            fields[prop] = fill_info(fields.get(prop), (None, info[1], True))
                    elif call.func.attr in ('append', 'add', 'insert'):
                        info = self.value_info(call.args[0], resolver, fields, local, class_name, registries)
                        if info[0]:
                            fields[prop] = fill_info(fields.get(prop), (None, info[0], True))
        return fields, params

    def receiver_type(self, node, class_name, fields, params, resolver, registries):
        """The class of an expression that a method is called on: self, a field, a parameter."""
        if isinstance(node, ast.Name):
            if node.id == 'self':
                return class_name
            if node.id in params:
                return params[node.id][0]
            full = resolver.resolve_name(node.id)
            if full and full in self.module_registries:
                return self.module_registries[full][0]
            if node.id in registries:
                return registries[node.id][0]
            return None
        if isinstance(node, ast.Attribute):
            prop = own_property(node)
            if prop is not None:
                return fields.get(prop, (None, None, False))[0]
            return self.value_info(node, resolver, fields, params, class_name, registries)[0]
        if isinstance(node, ast.Call) and isinstance(node.func, (ast.Name, ast.Attribute)):
            return resolver.resolve_dotted(node.func)
        if isinstance(node, ast.Subscript):
            return self.value_info(node, resolver, fields, params, class_name, registries)[0]
        return None

    def kept_receiver_info(self, node, class_name, fields, params, resolver, registries):
        """The object a method is called on when it is kept in a field or a module registry: its type."""
        if isinstance(node, ast.Name):
            full = resolver.resolve_name(node.id)
            info = self.module_registries.get(full) if full else None
            if info is None:
                info = registries.get(node.id)
            if info is None:
                return None, False
            return info, True
        if isinstance(node, ast.Subscript):
            info, kept = self.kept_receiver_info(node.value, class_name, fields, params, resolver, registries)
            if kept and info[1]:
                return (info[1], None, False), True
            return info, kept
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Attribute) and node.func.attr == 'get' and node.args:
                info, kept = self.kept_receiver_info(node.func.value, class_name, fields, params, resolver, registries)
                if kept:
                    if info[1]:
                        return (info[1], None, False), True
                    if info[0]:
                        return (info[0], None, False), True
                return (None, None, False), kept
            return (None, None, False), False
        if isinstance(node, ast.Attribute):
            prop = own_property(node)
            if prop is not None:
                info = fields.get(prop)
                if info is None:
                    return (None, None, False), False
                if info[1]:
                    return (info[1], None, False), True
                return info, True
            # a field of another held object, or Class.FIELD
            info = self.value_info(node, resolver, fields, params, class_name, registries)
            return info, bool(info[0] or info[1])
        return (None, None, False), False


    def join(self, records):
        """Prove what was read: only now all classes and functions of the project are known."""
        types = Types(records)
        for sign in self.signs:
            sign.join(records, types)
        one_name_per_class(records)
        keep_more_exact(records)


def keep_more_exact(records):
    """The steps of an abstract factory are no template method of the same class besides."""
    for record in records:
        groups = record.get('groups') or ()
        factories = {one['name'] for one in groups if one['kind'] == 'abstract_factory'}
        if factories:
            record['groups'] = [one for one in groups
                                if one['kind'] != 'template_method' or one['name'].split('::', 1)[0] not in factories]
