"""How design patterns look in the words of Python.

Every language has its own file of signs, read by its own reader. The answer is the same for all, so nothing after
the reader knows the language: a record gets `groups`, each {kind, name, file, line, parts}, where a part is the full name
of a class or a function.
"""
import ast
import importlib
import os
import re

from .sign_groups import Types, join_factory_methods, join_one_class, join_prototypes, join_states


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


class OneClassSigns:
    """Patterns one class shows alone, the twins of readOneClass in signs_php.php."""

    def __init__(self):
        self.found = []  # (kind, class, type it must be or None, file, line, names of the methods passed on)

    def read(self, node, name, rel, resolver):
        """The signs of one class; the types come from the annotations of the constructor."""
        methods = [one for one in node.body if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))]
        given, lists = self.given_objects(methods, resolver)
        forwards = {}
        seen = set()

        def add(kind, place, of_type=None, same=()):
            if kind not in seen:
                seen.add(kind)
                self.found.append((kind, name, of_type, rel, place.lineno, set(same)))

        for method in methods:
            params = [one.arg for one in method.args.args[1:]]
            if method.name == '__iter__':
                add('iterator', method)
            for one in ast.walk(method):
                if isinstance(one, ast.Call) and isinstance(one.func, ast.Attribute):
                    held = own_property(one.func.value)
                    if one.func.attr == method.name and held in given:
                        forwards.setdefault(given[held], []).append((one, way_of(method.body, one), method.name, held))
                    source = one.func.value.id if isinstance(one.func.value, ast.Name) else None
                    if one.func.attr == method.name and source in params and len(params) > 1 and source.startswith('next'):
                        add('chain_of_responsibility', one, same=[method.name])
                    if (source in params and one.func.attr.startswith('visit') and one.args
                            and isinstance(one.args[0], ast.Name) and one.args[0].id == 'self'):
                        add('visitor', one, same=[method.name])
                elif isinstance(one, ast.Call) and isinstance(one.func, ast.Name) and one.func.id in params and one.func.id in ('next', 'call_next', 'next_'):
                    add('chain_of_responsibility', one, same=[method.name])
                elif isinstance(one, ast.For) and own_property(one.iter) in lists and isinstance(one.target, ast.Name):
                    if any(isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == method.name
                           and isinstance(call.func.value, ast.Name) and call.func.value.id == one.target.id for call in ast.walk(one)):
                        add('composite', one, lists[own_property(one.iter)])
            if method.name == '__new__':
                kept = next((one for one in ast.walk(method) if isinstance(one, ast.Assign) and isinstance(one.targets[0], ast.Attribute)
                             and isinstance(one.targets[0].value, ast.Name) and one.targets[0].value.id in ('cls', node.name)
                             and isinstance(one.value, ast.Call) and isinstance(one.value.func, ast.Attribute)
                             and one.value.func.attr == '__new__'), None)
                if kept:
                    add('singleton', kept)
        for of_type, calls in forwards.items():
            if len({held for _, _, _, held in calls}) > 1:
                continue  # a node with two sides, not a wrapper
            ways = sorted({way for _, way, _, _ in calls})
            add('decorator' if 'decorator' in ways else ways[0], calls[0][0], of_type, [own for _, _, own, _ in calls])

    def given_objects(self, methods, resolver):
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


def collected(function, own):
    """{list: names of the functions whose answers go into it}: list.extend(f(…)), list += f(…), [*f(…), *g(…)], f(…) + g(…).

    list.append(f(…)) is another thing: a rule may find nothing or a lot, a row of a report is always one.

    `own(call)` gives the full name of the called function, or None. An answer may wait in a variable first.
    """
    given = {}
    for node in ast.walk(function):
        if isinstance(node, ast.Assign) and own(node.value):
            for target in node.targets:
                for one in target.elts if isinstance(target, ast.Tuple) else [target]:
                    if isinstance(one, ast.Name):
                        given.setdefault(one.id, set()).add(own(node.value))
    lists = {}

    def put(name, node):
        node = node.value if isinstance(node, ast.Starred) else node
        lists.setdefault(name, set()).update({own(node)} - {None} or (given.get(node.id, set()) if isinstance(node, ast.Name) else set()))

    for node in ast.walk(function):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ('extend', 'update')
                and isinstance(node.func.value, ast.Name) and node.args):
            put(node.func.value.id, node.args[0])
        elif isinstance(node, ast.AugAssign) and isinstance(node.op, (ast.Add, ast.BitOr)) and isinstance(node.target, ast.Name):
            put(node.target.id, node.value)
        elif isinstance(node, ast.List):
            for one in node.elts:
                if isinstance(one, ast.Starred):
                    put(node.lineno, one)
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            for one in (node.left, node.right):
                put('+', one)
    return lists


def filters(body, own):
    """{name: functions one after another take what it holds and give it back}: data = f(data), then data = g(h(data)).

    Only steps that follow each other count: the same list of statements, or an `if` without `else`, a step that may be left
    out. Steps in different ways of a condition are a choice. f(data) alone changes the data in its place.
    """
    kept, changed = {}, {}

    def through(call, name):
        """The functions of the call from the inside out, when they take the name."""
        while isinstance(call, ast.Call):
            given = call.args + [one.value for one in call.keywords]
            inner = [one for one in given if isinstance(one, ast.Call) and through(one, name)]
            if not own(call) or not (inner or any(isinstance(one, ast.Name) and one.id == name for one in given)):
                return []
            return (through(inner[0], name) if inner else []) + [own(call)]
        return []

    def read(steps):
        for one in steps:
            if isinstance(one, ast.If) and not one.orelse and not isinstance(one.body[-1], (ast.Return, ast.Continue, ast.Break, ast.Raise)):
                read(one.body)
            elif isinstance(one, ast.Assign):
                for target in one.targets:
                    for name in target.elts if isinstance(target, ast.Tuple) else [target]:
                        if isinstance(name, ast.Name):
                            kept.setdefault(name.id, []).extend(through(one.value, name.id))
            elif isinstance(one, ast.Expr) and isinstance(one.value, ast.Call) and one.value.args and isinstance(one.value.args[0], ast.Name):
                changed.setdefault(one.value.args[0].id, []).extend([own(one.value)] if own(one.value) else [])

    read(body)
    return {name: list(dict.fromkeys(steps + changed.get(name, []))) for name, steps in kept.items() if len(set(steps)) >= 2}


def last_word(name):
    """_debt_losses and _move_loss are brothers: the last word of the name without its plural."""
    word = name.rsplit('.', 1)[-1].lower().rstrip('_').rsplit('_', 1)[-1]
    return re.sub(r'(ss|x|ch|sh)es$|(?<!s)s$', r'\1', word)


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
            first = inner.elts[0] if isinstance(inner, ast.Tuple) else inner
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


def load_signs():
    """One sign object for every pattern file in signs/py, in the order of the names; test files and __init__ are skipped."""
    package = __name__.rpartition('.')[0]
    folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'signs', 'py')
    if not os.path.isdir(folder):
        return []
    found = []
    for name in sorted(os.listdir(folder)):
        if not name.endswith('.py') or name.startswith('__') or name.endswith('_test.py'):
            continue
        module = importlib.import_module(package + '.signs.py.' + name[:-3])
        found.append(module.Sign())
    return found


def method_returns_stored_copy(method):
    """Whether the method name says it hands out a stored copy rather than a prototype."""
    return method.name == '__init__' or method.name in ('snapshot', 'save', 'memento')


def signature_is_plain(method):
    """Whether a method takes optional parameters only with defaults, none required after the first."""
    positional = method.args.posonlyargs + method.args.args
    first_default = len(positional) - len(method.args.defaults)
    return not (any(index < first_default for index in range(1, len(positional)))
                or any(one is None for one in method.args.kw_defaults))


def own_attribute(node):
    """Whether an expression reads or writes an own field of self."""
    return any(isinstance(one, ast.Attribute) and own_property(one) is not None for one in ast.walk(node))


def copy_target(func, class_name, resolved):
    """The class a call copies from, when it is self, type(self), self.__class__ or the class name."""
    if (isinstance(func, ast.Call) and isinstance(func.func, ast.Name) and func.func.id == 'type'
            and func.args and isinstance(func.args[0], ast.Name) and func.args[0].id == 'self'):
        return class_name
    if (isinstance(func, ast.Attribute) and func.attr == '__class__'
            and isinstance(func.value, ast.Name) and func.value.id == 'self'):
        return class_name
    if isinstance(func, (ast.Name, ast.Attribute)) and resolved == class_name:
        return class_name
    return None


def uses_own_value(value):
    """Whether an argument is self or reads an own field of self."""
    return (isinstance(value, ast.Name) and value.id == 'self') or own_attribute(value)


def copy_call_uses_own(node):
    """Whether a copy call hands self or an own field to the constructor."""
    return any(uses_own_value(arg) for arg in node.args) or any(own_attribute(kw.value) for kw in node.keywords)


def is_copy_call(node, class_name, resolver):
    """Whether a call makes a copy of self or of the class with an own field or self in its arguments."""
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    resolved = resolver.resolve_dotted(func) if isinstance(func, (ast.Name, ast.Attribute)) else None
    if (resolved in ('copy.copy', 'copy.deepcopy') and node.args
            and isinstance(node.args[0], ast.Name) and node.args[0].id == 'self'):
        return True
    if copy_target(func, class_name, resolved) is None:
        return False
    return copy_call_uses_own(node)


def root_name(target):
    """The root name a target reads or writes through attributes and subscripts."""
    root = target
    while isinstance(root, (ast.Attribute, ast.Subscript)):
        root = root.value
    return root.id if isinstance(root, ast.Name) else None


def scan_copy_assign(one, copied, mutated, class_name, resolver):
    """Scan assignments for copied locals and changes made through them."""
    for target in one.targets:
        if isinstance(target, ast.Name):
            if is_copy_call(one.value, class_name, resolver):
                copied.add(target.id)
            else:
                copied.discard(target.id)
        else:
            name = root_name(target)
            if name in copied:
                mutated.add(name)


def scan_copy_mutation(one, copied, mutated):
    """Scan an augmented or annotated assignment for a change made through a copied local."""
    name = root_name(one.target)
    if name in copied:
        mutated.add(name)


def copied_and_mutated(method, class_name, resolver):
    """The locals holding a copy of self and the copied locals the method changes."""
    copied = set()
    mutated = set()
    for node in ast.walk(method):
        if isinstance(node, ast.Assign):
            scan_copy_assign(node, copied, mutated, class_name, resolver)
        elif isinstance(node, (ast.AugAssign, ast.AnnAssign)):
            scan_copy_mutation(node, copied, mutated)
    return copied, mutated


def returns_copy(method, class_name, resolver, copied, mutated):
    """Whether the method returns a copy of self or an unchanged copied local."""
    for node in ast.walk(method):
        if not (isinstance(node, ast.Return) and node.value is not None):
            continue
        if is_copy_call(node.value, class_name, resolver):
            return True
        if isinstance(node.value, ast.Name) and node.value.id in copied and node.value.id not in mutated:
            return True
    return False


class PythonSigns:
    """Strategy: a table of functions or classes, one is taken by key and called.

    Factory Method: a parent calls its own method, and its children return a new object from it.
    Specification: many rules of one kind in one file, their answers go into one list.
    Pipes and Filters: three or more functions one after another take the same data and give it back.
    """

    def __init__(self):
        self.tables = {}  # table -> the functions and classes in it, None for a lambda
        self.table_calls = {}  # table -> the file and the line that take a part by key and call it
        self.one_class = OneClassSigns()
        self.rules = {}  # (file, last word) -> {function that collects: (line, functions whose answers it collects)}
        self.pipes = []  # (file, line, function, its filters)
        self.methods = {}  # class -> method -> {'called': line, 'creates': the classes it returns}
        self.class_fields = {}  # class -> field -> (base class, item class, is a collection)
        self.class_params = {}  # class -> constructor parameter -> the same
        self.module_registries = {}  # module.name -> the same
        self.state_calls = []  # (context, family, field, file, line)
        self.state_writes = []  # (writer, target or None, field, assigned class, file, line, writing method)
        self.setters = {}  # context -> method -> field
        self.setter_calls = []  # (writer, target or None, method, assigned class, file, line, calling method)
        self.callers = {}  # class -> method -> {methods that call it on self}
        self.copies = []  # (class, method, file, line)
        self.kept_calls = []  # (method, receiver type, file, line)
        self.classes = []  # (node, full name) of the module being read
        self.signs = load_signs()

    def read(self, tree, module, rel, resolver):
        """Tables of parts, and the places that call a part taken by key: TABLE[key](…) or TABLE.get(key)(…)."""
        for node in tree.body:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
            if targets and isinstance(node.value, ast.Dict) and node.value.values:
                parts = [None if isinstance(one, ast.Lambda) else resolver.resolve_dotted(one) or ''
                         if isinstance(one, (ast.Name, ast.Attribute)) else '' for one in node.value.values]
                for target in targets:
                    if isinstance(target, ast.Name):
                        self.tables[module + '.' + target.id if module else target.id] = parts
        registries = self.read_registries(tree, module, resolver)
        classes = [(node, module + '.' + node.name if module else node.name)
                   for node in tree.body if isinstance(node, ast.ClassDef)]
        for _ in range(2):  # a second look lets a field name the class declared later in the file
            for node, full in classes:
                self.class_fields[full], self.class_params[full] = self.fields_of(node, full, resolver, registries)
        for node, full in classes:
            self.read_state_prototype(node, full, rel, resolver, registries)
        self.read_module_kept_calls(tree, rel, resolver, registries)
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                self.read_methods(node, module, resolver)
                self.one_class.read(node, module + '.' + node.name if module else node.name, rel, resolver)
                self.read_functions(node.body, module + '.' + node.name if module else node.name, rel, resolver)
        self.read_functions(tree.body, module, rel, resolver)
        for node in ast.walk(tree):
            taken = node.func if isinstance(node, ast.Call) else None
            if isinstance(taken, ast.Subscript):
                table, key = taken.value, taken.slice
            elif isinstance(taken, ast.Call) and isinstance(taken.func, ast.Attribute) and taken.func.attr == 'get' and taken.args:
                table, key = taken.func.value, taken.args[0]
            else:
                continue
            if isinstance(key, ast.Constant) or not isinstance(table, (ast.Name, ast.Attribute)):
                continue  # a fixed key chooses nothing
            name = resolver.resolve_dotted(table)
            if name:
                self.table_calls.setdefault(name, (rel, node.lineno))
        self.classes = classes_of(tree, module)
        for sign in self.signs:
            sign.read(self, tree, module, rel, resolver)

    def read_functions(self, body, home, rel, resolver):
        """What a function does with the answers of others: collects them, or hands the data from one to the next."""
        functions = [one for one in body if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))]
        names = {one.name for one in functions}

        def own(call):
            called = call.func if isinstance(call, ast.Call) else None
            name = called.id if isinstance(called, ast.Name) else own_property(called)
            return (home + '.' + name if home else name) if name in names else None

        def called(call):
            # a filter may live in another file, a rule of the same family stands beside
            return own(call) or (resolver.resolve_dotted(call.func) if isinstance(call.func, (ast.Name, ast.Attribute)) else None)

        for one in functions:
            for steps in filters(one.body, called).values():
                self.pipes.append((rel, one.lineno, home + '.' + one.name if home else one.name, steps))
            for found in collected(one, own).values():
                for word in {last_word(name) for name in found}:
                    same = {name for name in found if last_word(name) == word}
                    if len(same) >= 3:
                        name = home + '.' + one.name if home else one.name
                        line, known = self.rules.setdefault((rel, word), {}).get(name, (one.lineno, set()))
                        self.rules[rel, word][name] = (line, known | same)

    def read_methods(self, node, module, resolver):
        """Which methods a class calls on itself, and what the methods that only create return."""
        found = self.methods[module + '.' + node.name if module else node.name] = {}
        for method in node.body:
            if not isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            returns = [one.value for one in ast.walk(method) if isinstance(one, ast.Return)]
            made = [resolver.resolve_dotted(one.func) if isinstance(one, ast.Call) and isinstance(one.func, (ast.Name, ast.Attribute))
                    else None for one in returns]
            found.setdefault(method.name, {})['creates'] = made if made and all(made) else []
            for one in ast.walk(method):
                if (isinstance(one, ast.Call) and isinstance(one.func, ast.Attribute)
                        and isinstance(one.func.value, ast.Name) and one.func.value.id == 'self'):
                    found.setdefault(one.func.attr, {}).setdefault('called', one.lineno)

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
                return info[1], None, False
            return info, kept
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Attribute) and node.func.attr == 'get' and node.args:
                info, kept = self.kept_receiver_info(node.func.value, class_name, fields, params, resolver, registries)
                if kept:
                    if info[1]:
                        return info[1], None, False
                    if info[0]:
                        return info[0], None, False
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

    def read_copy_method(self, method, class_name, rel, resolver, fields, params):
        """A method that returns a copy of self, unless it builds a new value by changing the copy."""
        if method_returns_stored_copy(method) or not signature_is_plain(method):
            return
        copied, mutated = copied_and_mutated(method, class_name, resolver)
        if returns_copy(method, class_name, resolver, copied, mutated):
            self.copies.append((class_name, method.name, rel, method.lineno))

    def read_state_prototype(self, node, class_name, rel, resolver, registries):
        """State: calls on a state field, and the places that put another state into it."""
        fields = self.class_fields.get(class_name, {})
        params = self.class_params.get(class_name, {})
        methods = [one for one in node.body if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))]
        for method in methods:
            for one in ast.walk(method):
                if isinstance(one, ast.Call) and isinstance(one.func, ast.Attribute) and own_property(one.func.value) is not None:
                    self.callers.setdefault(class_name, {}).setdefault(one.func.attr, set()).add(method.name)
        for method in methods:
            if method.name == '__init__':
                continue
            local = {one.arg for one in method.args.args + method.args.kwonlyargs}
            for stmt in ast.walk(method):
                if isinstance(stmt, ast.Assign):
                    for target in stmt.targets:
                        prop = own_property(target)
                        if prop is not None and isinstance(stmt.value, ast.Name) and stmt.value.id in local:
                            self.setters.setdefault(class_name, {})[method.name] = prop
        for method in methods:
            for one in ast.walk(method):
                if isinstance(one, ast.Call) and isinstance(one.func, ast.Attribute):
                    prop = own_property(one.func.value)
                    if prop is not None and prop in fields:
                        info = fields[prop]
                        if info[0] and not info[2]:
                            self.state_calls.append((class_name, info[0], prop, rel, one.lineno))
                    info, kept = self.kept_receiver_info(one.func.value, class_name, fields, params, resolver, registries)
                    if kept and info[0]:
                        self.kept_calls.append((one.func.attr, info[0], rel, one.lineno))
                    target_type = self.receiver_type(one.func.value, class_name, fields, params, resolver, registries)
                    for arg in one.args:
                        arg_info = self.value_info(arg, resolver, fields, params, class_name, registries)
                        if arg_info[0]:
                            self.setter_calls.append((class_name, target_type, one.func.attr, arg_info[0], rel, one.lineno, method.name))
                elif isinstance(one, ast.Assign) and method.name != '__init__':
                    for target in one.targets:
                        prop = own_property(target)
                        if prop is not None:
                            info = self.value_info(one.value, resolver, fields, params, class_name, registries)
                            if info[0]:
                                self.state_writes.append((class_name, class_name, prop, info[0], rel, one.lineno, method.name))
                        elif isinstance(target, ast.Attribute):
                            target_type = self.receiver_type(target.value, class_name, fields, params, resolver, registries)
                            info = self.value_info(one.value, resolver, fields, params, class_name, registries)
                            if info[0]:
                                self.state_writes.append((class_name, target_type, target.attr, info[0], rel, one.lineno, method.name))
                elif isinstance(one, ast.AnnAssign) and method.name != '__init__':
                    prop = own_property(one.target)
                    if prop is not None:
                        info = self.value_info(one.value, resolver, fields, params, class_name, registries)
                        if info[0]:
                            self.state_writes.append((class_name, class_name, prop, info[0], rel, one.lineno, method.name))
            self.read_copy_method(method, class_name, rel, resolver, fields, params)

    def read_module_kept_calls(self, tree, rel, resolver, registries):
        """Calls on objects kept in module-level registries, outside class methods."""
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for call in ast.walk(node):
                if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute):
                    info, kept = self.kept_receiver_info(call.func.value, '', {}, {}, resolver, registries)
                    if kept and info[0]:
                        self.kept_calls.append((call.func.attr, info[0], rel, call.lineno))

    def join(self, records):
        """Keep a table when all its parts are functions or classes of this project, at least three different ones."""
        types = Types(records)
        join_one_class(self.one_class.found, types)
        # a method that returns text or a foreign object creates nothing of this project
        ours = {name: {one: {**facts, 'creates': bool(facts['creates']) and set(facts['creates']) <= set(types.all)} if 'creates' in facts else facts
                       for one, facts in own.items()} for name, own in self.methods.items()}
        join_factory_methods(ours, types)
        join_states(self.state_calls, self.state_writes, self.setters, self.setter_calls, types,
                    self.callers, {name: {'__init__'} for name in self.callers})
        join_prototypes(self.copies, self.kept_calls, [], types)
        known = {one['name'] for one in records if one['kind'] != 'module'}
        known |= {one['name'] + '.' + fn if one['name'] else fn for one in records if one['kind'] == 'module' for fn in one['methods']}
        for (rel, _), rows in sorted(self.rules.items()):
            # one rule may collect others, then it is no rule itself; four are a family, three may meet by chance
            parts = {one for _, same in rows.values() for one in same} - set(rows)
            home = next((one for one in records if one['file'] == rel), None)
            if len(parts) >= 4 and home is not None:
                name, (line, _) = max(rows.items(), key=lambda row: (len(row[1][1]), row[0]))
                home.setdefault('groups', []).append({'kind': 'specification', 'name': name, 'file': rel, 'line': line, 'parts': sorted(parts)})
        for rel, line, name, steps in self.pipes:
            parts = {one for one in steps if one in known and one != name}
            home = next((one for one in records if one['file'] == rel), None)
            if len(parts) >= 3 and home is not None:
                home.setdefault('groups', []).append({'kind': 'pipes_and_filters', 'name': name, 'file': rel, 'line': line, 'parts': sorted(parts)})
        for table, (rel, line) in sorted(self.table_calls.items()):
            parts = {one for one in self.tables.get(table, ()) if one is not None}
            if len(parts) >= 3 and parts <= known:
                home = next((one for one in records if one['file'] == rel), None)
                if home is not None:
                    home.setdefault('groups', []).append({'kind': 'strategy', 'name': table, 'file': rel, 'line': line, 'parts': sorted(parts)})
        for sign in self.signs:
            sign.join(records, types)
        keep_more_exact(records)


def keep_more_exact(records):
    """The steps of an abstract factory are no template method of the same class besides."""
    for record in records:
        groups = record.get('groups') or ()
        factories = {one['name'] for one in groups if one['kind'] == 'abstract_factory'}
        if factories:
            record['groups'] = [one for one in groups
                                if one['kind'] != 'template_method' or one['name'].split('::', 1)[0] not in factories]
