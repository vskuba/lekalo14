#!/usr/bin/env python3
"""Mechanical facts of a Python project: classes, modules, links. Reads only.

Uses only the standard library (ast). Python 3.11+.
"""
import ast
from dataclasses import dataclass
import functools
import json
import os
import re
import sys
import tokenize

from .signs_py import PythonSigns

SKIP_DIRS = {'.git', '.venv', '__pycache__', 'build', 'node_modules', 'tests'}
HERE = os.path.dirname(os.path.abspath(__file__))


def catalog_criteria():
    with open(os.path.join(HERE, 'catalog.json'), encoding='utf-8') as fh:
        data = json.load(fh)
    return data['list']


def module_name(root, path):
    rel = os.path.relpath(path, root).replace(os.sep, '/')
    parts = rel[:-3].split('/')
    is_package = parts[-1] == '__init__'
    if is_package:
        parts = parts[:-1]
    name = '.'.join(parts)
    if not name:
        name = os.path.basename(os.path.abspath(root))
    return name, is_package


def is_test_file(path):
    name = os.path.basename(path)
    return name == 'conftest.py' or name.startswith('test_') or name.endswith('_test.py')


def asked_files():
    """The files the map asked for, or None when the reader is run by hand and reads whole folders."""
    listed = os.environ.get('LEKALO14_FILES')
    if not listed:
        return None
    with open(listed, 'rb') as fh:
        return {os.fsdecode(one) for one in fh.read().split(b'\0')}


def source_files(root, dirs):
    found, asked = [], asked_files()
    for one in dirs:
        base = os.path.join(root, one)
        if os.path.isfile(base):
            if base.endswith('.py') and not is_test_file(base):
                found.append(base)
            continue
        for current, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            for name in sorted(filenames):
                if not name.endswith('.py') or is_test_file(name):
                    continue
                path = os.path.join(current, name)
                if asked is None or os.path.relpath(path, root).replace(os.sep, '/') in asked:
                    found.append(path)
    return found


def read_source(path):
    with tokenize.open(path) as fh:
        return fh.read()


def dotted_parts(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return list(reversed(parts))
    return None


def last_name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Subscript):
        return last_name(node.value)
    if isinstance(node, ast.Call):
        return last_name(node.func)
    return None


DB_PREFIXES = ('sqlite3', 'sqlalchemy', 'django.db', 'psycopg', 'psycopg2', 'pymysql',
               'redis', 'pymongo', 'motor', 'peewee', 'tortoise', 'asyncpg', 'databases')
HTTP_PREFIXES = ('requests', 'httpx', 'urllib', 'aiohttp', 'socket', 'http.client')
CACHE_PREFIXES = ('redis', 'cachetools', 'memcache', 'diskcache')
EVENT_PREFIXES = ('queue', 'asyncio.queues', 'bus', 'events', 'signals', 'dispatcher')
CONFIG_PREFIXES = ('os', 'configparser', 'dotenv')
SECRET_PREFIXES = ('hashlib', 'hmac', 'secrets', 'bcrypt', 'cryptography', 'base64')
FILE_PREFIXES = ('pathlib', 'io', 'os')

# A receiver name that says where its object came from: self.logger, self.db, ...
HINT_FAMILIES = {
    'logger': {'log'}, 'log': {'log'},
    'db': {'db'}, 'conn': {'db'}, 'cursor': {'db'}, 'session': {'db'}, 'database': {'db'},
    'cache': {'cache'}, 'redis': {'cache', 'db'},
    'http': {'http'}, 'client': {'http'}, 'requests': {'http'}, 'api': {'http'},
    'queue': {'event'}, 'bus': {'event'}, 'events': {'event'}, 'dispatcher': {'event'},
    'hash': {'hash', 'secret'}, 'digest': {'hash', 'secret'},
    'path': {'file'}, 'file': {'file'}, 'fh': {'file'},
    'config': {'config'}, 'settings': {'config'}, 'environ': {'config'},
}

REGEX_METHODS = {'match', 'search', 'finditer', 'findall', 'sub', 'subn', 'fullmatch',
                 'split', 'splitlines'}


def families_of_full(full):
    """Where a resolved dotted name comes from: the family of its module."""
    if not full:
        return set()
    out = set()
    for prefix in DB_PREFIXES:
        if full == prefix or full.startswith(prefix + '.'):
            out.add('db')
    if 'redis' in out:
        out.add('cache')
    for prefix in HTTP_PREFIXES:
        if full == prefix or full.startswith(prefix + '.'):
            out.add('http')
    for prefix in CACHE_PREFIXES:
        if full == prefix or full.startswith(prefix + '.'):
            out.add('cache')
    if full == 'logging' or full.startswith('logging.'):
        out.add('log')
    for prefix in EVENT_PREFIXES:
        if full == prefix or full.startswith(prefix + '.'):
            out.add('event')
    for prefix in ('configparser', 'dotenv'):
        if full == prefix or full.startswith(prefix + '.'):
            out.add('config')
    if full == 'os.environ' or full.startswith('os.environ.') or full == 'os.getenv':
        out.add('config')
    for prefix in SECRET_PREFIXES:
        if full == prefix or full.startswith(prefix + '.'):
            out.add('secret')
    if full.startswith('hashlib.') or full.startswith('hmac.'):
        out.add('hash')
    for prefix in FILE_PREFIXES:
        if full == prefix or full.startswith(prefix + '.'):
            out.add('file')
    return out


def _has_prefix(full, prefixes):
    return any(full == p or full.startswith(p + '.') for p in prefixes)


class Resolver:
    """Names of a module resolved through its imports and its own definitions."""

    def __init__(self, module, is_package, tree, beside=()):
        self.module = module
        self.is_package = is_package
        self.aliases = {}
        self.kinds = {}
        self.locals = {}
        self.local_classes = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.asname:
                        self.aliases[alias.asname] = alias.name
                        self.kinds[alias.asname] = 'module'
                    else:
                        root = alias.name.split('.')[0]
                        self.aliases[root] = root
                        self.kinds[root] = 'module'
            elif isinstance(node, ast.ImportFrom):
                base = self._base(module, is_package, node.level, node.module)
                if not node.level and base.split('.')[0] in beside:
                    base = beside[base.split('.')[0]] + '.' + base  # a script imports the file beside it
                for alias in node.names:
                    if alias.name == '*':
                        continue
                    target = base + '.' + alias.name if base else alias.name
                    if node.level and alias.name:
                        # from . import name: the name may be a module of the package
                        target = (base + '.' + alias.name) if base else alias.name
                    local = alias.asname or alias.name
                    self.aliases[local] = target
                    self.kinds[local] = 'from'
            elif isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                # only module-level definitions resolve to themselves in this map
                if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    self._maybe_local(node)
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                full = module + '.' + node.name if module else node.name
                self.locals[node.name] = full
                if isinstance(node, ast.ClassDef):
                    self.local_classes.add(node.name)
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in targets:
                    if isinstance(target, ast.Name):
                        self.locals.setdefault(target.id, module + '.' + target.id if module else target.id)
        # module-level assignments: WORD = re.compile(...), logger = logging.getLogger(...),
        # conn = sqlite3.connect(...), cache = Redis(...) - later uses know their origin.
        self.module_origins = {}
        for node in tree.body:
            if isinstance(node, ast.Assign):
                targets, value = node.targets, node.value
            elif isinstance(node, ast.AnnAssign):
                targets, value = [node.target], node.value
            else:
                continue
            if not isinstance(value, ast.Call):
                continue
            families = self.origin_of_call(value)
            if families:
                for target in targets:
                    if isinstance(target, ast.Name):
                        self.module_origins[target.id] = families

    def origin_of_call(self, call):
        """The family of the object a call makes: re.compile, a DB connection, a logger, ..."""
        func = call.func
        if isinstance(func, ast.Name) and func.id == 'open':
            return {'file'}
        resolved = self.resolve_dotted(func) if isinstance(func, (ast.Name, ast.Attribute)) else None
        if not resolved:
            return set()
        if resolved == 're.compile' or (resolved.endswith('.compile') and _has_prefix(resolved, ('re',))):
            return {'regex'}
        families = families_of_full(resolved)
        last = resolved.split('.')[-1]
        if last in ('Path', 'PosixPath', 'WindowsPath') and _has_prefix(resolved, ('pathlib',)):
            families.add('file')
        if _has_prefix(resolved, ('hashlib', 'hmac')) and last in ('sha256', 'sha1', 'md5', 'sha512',
                                                                    'sha3_256', 'blake2b', 'blake2s', 'new'):
            families |= {'hash', 'secret'}
        if func is not None and isinstance(func, ast.Attribute) and func.attr == 'open':
            families.add('file')
        return families

    def _maybe_local(self, node):
        # kept for a walk that may meet nested definitions; module.body pass is authoritative
        return None

    @staticmethod
    def _base(module, is_package, level, target):
        if not level:
            return target or ''
        package = module if is_package else module.rpartition('.')[0]
        parts = package.split('.') if package else []
        if level > 1:
            parts = parts[:max(0, len(parts) - (level - 1))]
        base = '.'.join(parts)
        if target:
            return base + '.' + target if base else target
        return base

    def resolve_name(self, name):
        if name in self.aliases:
            return self.aliases[name]
        if name in self.locals:
            return self.locals[name]
        return None

    def resolve_dotted(self, node):
        parts = dotted_parts(node)
        if not parts:
            return None
        head = parts[0]
        target = self.aliases.get(head) or self.locals.get(head)
        if target is None:
            return None
        if len(parts) == 1:
            return target
        return target + '.' + '.'.join(parts[1:])

    def name_of(self, node):
        resolved = self.resolve_dotted(node)
        if resolved is not None:
            return resolved
        parts = dotted_parts(node)
        if parts:
            return '.'.join(parts)
        return None


class Facts:
    def __init__(self, criteria):
        self.criteria = criteria
        self.rules = {'functions': [], 'calls': [], 'constants': [], 'new': [], 'full': []}
        for crit in criteria:
            for kind in self.rules:
                pattern = (crit.get('find_py') or {}).get(kind)
                if pattern:
                    self.rules[kind].append((crit['id'], re.compile(pattern)))
        self.records = []
        self.signs = PythonSigns()

    def new_record(self, name, kind, file, node, ext, impl, ctor, lines):
        return {
            'name': name,
            'kind': kind,
            'file': file,
            'ext': ext,
            'impl': impl,
            'lines': lines,
            'dec': 0,
            'uses': {},
            'ctor': ctor,
            'new': [],
            'methods': {},
            'crit': {},
            'span': {},
            'hits': {},
        }

    def record(self, record):
        self.records.append(record)


def line_count(text):
    return len(text.splitlines())


def function_scope(body):
    """Functions at one scope: descend into control statements, not into defs or classes."""
    for node in body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield node
        elif isinstance(node, ast.ClassDef):
            continue
        else:
            for field, value in ast.iter_fields(node):
                if isinstance(value, list):
                    for item in value:
                        if isinstance(item, ast.stmt):
                            yield from function_scope([item])
                elif isinstance(value, ast.stmt):
                    yield from function_scope([value])


def classes_in(tree):
    """All classes of a module with their dotted names, in source order."""
    found = []

    def walk(node, prefix):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                full = (prefix + '.' + child.name) if prefix else child.name
                found.append((child, full))
                walk(child, full)
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                # a class local to a function still gets a record; functions add no name part
                walk(child, prefix)
            else:
                walk(child, prefix)

    module_prefix = ''
    walk(tree, module_prefix)
    found.sort(key=lambda item: (item[0].lineno, item[0].col_offset))
    return found


def instantiated(call, resolver):
    """Resolved class name of a constructor-like call, or None."""
    func = call.func
    if isinstance(func, ast.Name):
        name = func.id
        resolved = resolver.resolve_dotted(func) or name
        return resolved if (name[:1].isupper() or name in resolver.local_classes) else None
    if isinstance(func, ast.Attribute):
        parts = dotted_parts(func)
        if not parts:
            return None
        last = parts[-1]
        resolved = resolver.resolve_dotted(func) or '.'.join(parts)
        root = parts[0]
        if last[:1].isupper() and (root in resolver.aliases or root in resolver.locals):
            return resolved
        return None
    return None


def collect_uses_and_new(nodes, resolver, record):
    """Count resolved names and class instantiations in the given AST nodes."""
    def add_use(name):
        record['uses'][name] = record['uses'].get(name, 0) + 1

    def walk(node):
        if isinstance(node, ast.ClassDef):
            return
        if isinstance(node, ast.Attribute):
            name = resolver.resolve_dotted(node)
            if name is not None:
                add_use(name)
                return
        elif isinstance(node, ast.Name):
            name = resolver.resolve_name(node.id)
            if name is not None:
                add_use(name)
            return
        elif isinstance(node, ast.Call):
            name = instantiated(node, resolver)
            if name is not None:
                record['new'].append(name)
        for child in ast.iter_child_nodes(node):
            walk(child)

    for node in nodes:
        walk(node)


def type_names(node, resolver):
    if node is None:
        return []
    if isinstance(node, (ast.Name, ast.Attribute)):
        name = resolver.name_of(node)
        return [name] if name else []
    if isinstance(node, ast.Constant):
        if isinstance(node.value, str):
            return [node.value]
        return []
    if isinstance(node, ast.Subscript):
        base = last_name(node.value)
        inner = node.slice
        if base in ('Optional', 'Union', 'Annotated'):
            if isinstance(inner, ast.Tuple):
                return [n for elt in inner.elts for n in type_names(elt, resolver)]
            return type_names(inner, resolver)
        out = []
        for elt in (inner.elts if isinstance(inner, ast.Tuple) else [inner]):
            out.extend(type_names(elt, resolver))
        return out
    if isinstance(node, ast.BinOp):
        return type_names(node.left, resolver) + type_names(node.right, resolver)
    if isinstance(node, (ast.Tuple, ast.List)):
        return [n for elt in node.elts for n in type_names(elt, resolver)]
    return []


def ctor_types(fn, resolver):
    if fn is None:
        return []
    out = []
    for arg in fn.args.args + fn.args.kwonlyargs:
        if arg.arg in ('self', 'cls'):
            continue
        out.extend(type_names(arg.annotation, resolver))
    for arg in (fn.args.vararg, fn.args.kwarg):
        if arg is not None:
            out.extend(type_names(arg.annotation, resolver))
    return out


def decorator_names(fn):
    out = []
    for d in fn.decorator_list:
        target = d.func if isinstance(d, ast.Call) else d
        name = last_name(target)
        if name:
            out.append(name)
    return out


def abstract_decorated(fn):
    return any(name in ('abstractmethod', 'abstractclassmethod', 'abstractstaticmethod',
                        'abstractproperty') for name in decorator_names(fn))


def _line(node):
    line = getattr(node, 'lineno', None)
    if line is not None:
        return line
    pattern = getattr(node, 'pattern', None)
    if pattern is not None:
        return getattr(pattern, 'lineno', 1)
    return 1


ARITHMETIC = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow, ast.MatMult)
ROUTE_NAMES = {'route', 'get', 'post', 'put', 'delete', 'patch', 'head', 'options',
               'websocket', 'api_route'}


def _is_wildcard_case(node):
    pattern = getattr(node, 'pattern', None)
    return isinstance(pattern, ast.MatchAs) and pattern.pattern is None


def detect_node(node, ctx):
    """Criteria found by the kind of a node."""
    out = []
    line = _line(node)
    if isinstance(node, ast.If):
        body = node.body
        guard = bool(body) and isinstance(body[0], ast.Raise)
        out.append(('guard' if guard else 'if', line))
    elif isinstance(node, ast.match_case):
        if not _is_wildcard_case(node):
            out.append(('case', line))
    elif isinstance(node, ast.IfExp):
        out.append(('ternary', line))
    elif isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.Or):
            out.append(('coalesce', line))
            out.append(('logic', line))
        elif isinstance(node.op, ast.And):
            out.append(('logic', line))
    elif isinstance(node, ast.BinOp):
        if isinstance(node.op, ARITHMETIC):
            out.append(('calc', line))
    elif isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
        out.append(('loop', line))
    elif isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
        out.append(('comprehension', line))
    elif isinstance(node, (ast.Yield, ast.YieldFrom)):
        out.append(('generator', line))
    elif isinstance(node, ast.ExceptHandler):
        out.append(('failure', line))
    elif isinstance(node, ast.Raise):
        out.append(('throw', line))
    elif isinstance(node, (ast.Try, ast.TryStar)):
        if node.finalbody:
            out.append(('finally', node.finalbody[0].lineno))
    elif isinstance(node, ast.With) or isinstance(node, ast.AsyncWith):
        out.append(('context', line))
    elif isinstance(node, ast.Await):
        out.append(('async', line))
    elif isinstance(node, ast.Lambda):
        out.append(('closure', line))
    elif isinstance(node, ast.Dict):
        keys = node.keys
        if len(keys) >= 3 and all(isinstance(k, ast.Constant) for k in keys):
            out.append(('map', line))
    elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
        if ctx.get('class') and ctx.get('method') != '__init__':
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if (isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name)
                        and target.value.id == 'self'):
                    out.append(('state', line))
                    break
    elif isinstance(node, ast.Attribute):
        parts = dotted_parts(node)
        if parts and len(parts) >= 2:
            name = parts[-2] + '::' + parts[-1]
            for cid, pattern in ctx['rules']['constants']:
                if pattern.search(name):
                    out.append((cid, line))
    return out


# A calls-pattern only counts when the receiver came from one of these families.
CALL_ORIGINS = {
    'store': {'db'}, 'remote': {'http'}, 'cache': {'cache'}, 'event': {'event'},
    'log': {'log'}, 'sql': {'db', 'orm'}, 'tx': {'db'}, 'config': {'config'},
    'file': {'file'}, 'secret': {'hash', 'secret'},
}


def _root_families(name, ctx):
    """Families of a bare name: its assignment in the module or function, or its import."""
    families = set(ctx.get('origins', {}).get(name, set()))
    target = ctx['resolver'].aliases.get(name) or ctx['resolver'].locals.get(name)
    if target:
        families |= families_of_full(target)
    families |= HINT_FAMILIES.get(name, set())
    return families


def _receiver_families(receiver, ctx):
    """Families of the object a method is called on, through imports and assignments."""
    if isinstance(receiver, ast.Name):
        return _root_families(receiver.id, ctx)
    if isinstance(receiver, ast.Attribute):
        parts = dotted_parts(receiver)
        if not parts:
            return set()
        families = _root_families(parts[0], ctx)
        if len(parts) >= 2:
            families |= HINT_FAMILIES.get(parts[-2], set())
        if parts[:2] == ['os', 'environ']:
            families.add('config')
        if 'objects' in parts:
            families.add('orm')
        return families
    if isinstance(receiver, ast.Call):
        families = set()
        resolved = ctx['resolver'].resolve_dotted(receiver.func) if isinstance(
            receiver.func, (ast.Name, ast.Attribute)) else None
        if resolved:
            families |= families_of_full(resolved)
            families |= ctx['resolver'].origin_of_call(receiver)
        if resolved and resolved.split('.')[-1] in ('Path', 'PosixPath', 'WindowsPath'):
            families.add('file')
        return families
    return set()


@dataclass


class CallView:
    """One call with its name, resolved target and receiver families."""
    node: object
    ctx: dict
    line: int
    func: object
    bare: object
    attr: object
    last: object
    names: list
    resolved: object
    families: set


def call_families(func, bare, resolved, ctx):
    """The receiver families of a call, through its bare name or its receiver."""
    if bare is not None:
        return families_of_full(resolved) if resolved else _root_families(bare, ctx)
    if isinstance(func, ast.Attribute):
        return _receiver_families(func.value, ctx)
    return set()


def call_view(node, ctx, names):
    """The line, name parts, resolution and receiver families of a call."""
    line = _line(node)
    func = node.func
    bare = func.id if isinstance(func, ast.Name) else None
    attr = func.attr if isinstance(func, ast.Attribute) else None
    last = bare if bare is not None else attr
    names = names or []
    resolved = ctx['resolver'].resolve_dotted(func) if isinstance(func, (ast.Name, ast.Attribute)) else None
    families = call_families(func, bare, resolved, ctx)
    return CallView(node, ctx, line, func, bare, attr, last, names, resolved, families)


def call_coalesce(view):
    """Criteria of a get call that takes a default."""
    if view.attr == 'get' and (len(view.node.args) >= 2 or any(k.arg == 'default' for k in view.node.keywords)):
        return [('coalesce', view.line)]
    return []


def static_call(view, parts):
    """Whether an attribute call looks like a static call on a named class."""
    if len(parts) < 2 or parts[-1] in ROUTE_NAMES:
        return False
    root = parts[0]
    root_name = view.ctx['resolver'].name_of(view.func.value) or root
    if not (root in view.ctx['resolver'].aliases or root in view.ctx['resolver'].locals):
        return False
    return root_name.split('.')[-1][:1].isupper()


def attribute_criteria(view):
    """Criteria of an attribute call: orm and static lookups."""
    if not isinstance(view.func, ast.Attribute):
        return []
    out = []
    parts = dotted_parts(view.func) or []
    if 'objects' in parts[:-1]:
        out.append(('orm', view.line))
    if static_call(view, parts):
        out.append(('static', view.line))
    return out


def regex_criterion(view):
    """Criterion of a regex method call on a regex receiver."""
    if view.attr in REGEX_METHODS and 'regex' in view.families:
        return [('regex', view.line)]
    return []


def recursion_criterion(view):
    """Criterion of a recursive call of an enclosing function name or self.name."""
    if isinstance(view.func, ast.Name) and view.func.id in view.names:
        return [('recursion', view.line)]
    if (isinstance(view.func, ast.Attribute) and isinstance(view.func.value, ast.Name)
            and view.func.value.id in ('self', 'cls') and view.func.attr in view.names):
        return [('recursion', view.line)]
    return []


def catalog_name_criteria(view):
    """Catalog function patterns on the last name, and call patterns filtered by receiver family."""
    out = []
    if view.last is None:
        return out
    for cid, pattern in view.ctx['rules']['functions']:
        if pattern.search(view.last):
            out.append((cid, view.line))
    for cid, pattern in view.ctx['rules']['calls']:
        if pattern.search(view.last) and (cid not in CALL_ORIGINS or view.families & CALL_ORIGINS[cid]):
            out.append((cid, view.line))
    return out


def catalog_full_criteria(view):
    """Catalog patterns on the resolved dotted name."""
    out = []
    if view.resolved is None:
        return out
    for cid, pattern in view.ctx['rules']['full']:
        if pattern.search(view.resolved):
            out.append((cid, view.line))
    return out


def catalog_new_criteria(view):
    """Catalog new patterns on the tail of the instantiated class, skipping exception classes."""
    out = []
    full = instantiated(view.node, view.ctx['resolver'])
    if full is None:
        return out
    tail = full.split('.')[-1]
    for cid, pattern in view.ctx['rules']['new']:
        if cid == 'new' and tail.endswith('Exception'):
            continue
        if pattern.search(tail):
            out.append((cid, view.line))
    return out


def detect_call(node, ctx, names=None):
    """Criteria found by a call: node rules and the Python regular expressions of find_py."""
    view = call_view(node, ctx, names)
    out = []
    out += call_coalesce(view)
    out += attribute_criteria(view)
    out += regex_criterion(view)
    out += recursion_criterion(view)
    out += catalog_name_criteria(view)
    out += catalog_full_criteria(view)
    out += catalog_new_criteria(view)
    return out


class FunctionWalker(ast.NodeVisitor):
    """Walks one method or module function; nested functions count to the outer one."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.names = [ctx['method']] if ctx.get('method') else []
        self.scope_depth = 0

    def hit(self, name, line):
        self.ctx['hit'](name, line)

    def generic_visit(self, node):
        for name, line in detect_node(node, self.ctx):
            self.hit(name, line)
        if isinstance(node, ast.Call):
            for name, line in detect_call(node, self.ctx, self.names):
                self.hit(name, line)
        super().generic_visit(node)

    def visit_ClassDef(self, node):
        return

    def visit_FunctionDef(self, node):
        self._visit_def(node)

    def visit_AsyncFunctionDef(self, node):
        self._visit_def(node)

    def _visit_def(self, node):
        line = node.lineno
        if node.decorator_list:
            self.hit('mark', min(d.lineno for d in node.decorator_list))
            for name in decorator_names(node):
                if name in ('route', 'get', 'post', 'put', 'delete', 'patch', 'head',
                            'options', 'websocket', 'api_route'):
                    self.hit('route', min(d.lineno for d in node.decorator_list))
                    break
        if isinstance(node, ast.AsyncFunctionDef):
            self.hit('async', line)
        self.names.append(node.name)
        for dec in node.decorator_list:
            self.visit(dec)
        self.visit(node.args)
        if node.returns is not None:
            self.visit(node.returns)
        for stmt in node.body:
            self.visit(stmt)
        self.names.pop()

    def visit_Lambda(self, node):
        for name, line in detect_node(node, self.ctx):
            self.hit(name, line)
        self.visit(node.args)
        self.visit(node.body)


def analyze_function(fn, record, method, ctx_hit, class_name, resolver, criteria):
    if method not in record['methods']:
        record['methods'][method] = 0
    record['span'][method] = [fn.lineno, fn.end_lineno]

    def hit(name, line):
        record['hits'].setdefault(method, []).append([name, line])
        record['crit'].setdefault(method, {})
        record['crit'][method][name] = record['crit'][method].get(name, 0) + 1
        record['methods'][method] = record['methods'].get(method, 0) + 1
        record['dec'] += 1

    # assignments inside the function: WORD = re.compile(...), logger = logging.getLogger(...),
    # conn = sqlite3.connect(...), fh = open(...) - later uses know their origin.
    origins = dict(getattr(resolver, 'module_origins', {}))
    for stmt in ast.walk(fn):
        if isinstance(stmt, ast.Assign):
            targets, value = stmt.targets, stmt.value
        elif isinstance(stmt, ast.AnnAssign):
            targets, value = [stmt.target], stmt.value
        else:
            continue
        if not isinstance(value, ast.Call):
            continue
        families = resolver.origin_of_call(value)
        if families:
            for target in targets:
                if isinstance(target, ast.Name):
                    origins[target.id] = families
    walker = FunctionWalker({'hit': hit, 'method': method, 'class': class_name,
                             'resolver': resolver, 'rules': criteria.rules, 'origins': origins})
    line = fn.lineno
    if fn.decorator_list:
        hit('mark', min(d.lineno for d in fn.decorator_list))
        for name in decorator_names(fn):
            if name in ('route', 'get', 'post', 'put', 'delete', 'patch', 'head',
                        'options', 'websocket', 'api_route'):
                hit('route', min(d.lineno for d in fn.decorator_list))
                break
    if isinstance(fn, ast.AsyncFunctionDef):
        hit('async', line)
    for dec in fn.decorator_list:
        walker.visit(dec)
    walker.visit(fn.args)
    if fn.returns is not None:
        walker.visit(fn.returns)
    for stmt in fn.body:
        walker.visit(stmt)


def class_kind(node, resolver, methods):
    bases = []
    for base in node.bases:
        bases.append(resolver.name_of(base) or last_name(base) or '')
    for keyword in node.keywords:
        if keyword.arg == 'metaclass':
            bases.append(resolver.name_of(keyword.value) or last_name(keyword.value) or '')
    simple = {b.split('.')[-1] for b in bases if b}
    is_protocol = 'Protocol' in simple
    is_abc = 'ABC' in simple or 'ABCMeta' in simple
    abstract = [abstract_decorated(fn) for fn in methods]
    if is_protocol or (methods and all(abstract)):
        return 'interface', bases
    if is_abc or any(abstract):
        return 'abstract', bases
    return 'class', bases


def active_record_facts(node, methods):
    """Whether the class writes itself to storage, and whether its Meta makes it abstract."""
    self_write = False
    for fn in methods:
        for sub in ast.walk(fn):
            if not isinstance(sub, ast.Call) or not isinstance(sub.func, ast.Attribute):
                continue
            if isinstance(sub.func.value, ast.Name) and sub.func.value.id == 'self' \
                    and sub.func.attr in ('save', 'delete', 'update', 'insert'):
                self_write = True
            if sub.args and isinstance(sub.args[0], ast.Name) and sub.args[0].id == 'self' \
                    and sub.func.attr in ('add', 'save', 'insert', 'update', 'delete'):
                self_write = True
    abstract_meta = False
    for stmt in node.body:
        if isinstance(stmt, ast.ClassDef) and stmt.name == 'Meta':
            for inner in stmt.body:
                if isinstance(inner, ast.Assign) and any(
                        isinstance(t, ast.Name) and t.id == 'abstract' for t in inner.targets) \
                        and isinstance(inner.value, ast.Constant) and inner.value.value is True:
                    abstract_meta = True
    return {'self_write': self_write, 'abstract_meta': abstract_meta}


def analyze_class(node, full_name, module, file, resolver, facts):
    methods = list(function_scope(node.body))
    kind, bases = class_kind(node, resolver, methods)
    init = next((fn for fn in methods if fn.name == '__init__'), None)
    record = facts.new_record(
        full_name, kind, file, node, bases, list(bases), ctor_types(init, resolver),
        node.end_lineno - node.lineno + 1,
    )
    record['ar'] = active_record_facts(node, methods)
    for fn in methods:
        analyze_function(fn, record, fn.name, None, full_name, resolver, facts)
    # names used by the class, including its bases and decorators, not nested classes
    scope_nodes = list(node.decorator_list) + list(node.bases) + list(node.keywords)
    for fn in methods:
        scope_nodes.append(fn)
    for stmt in node.body:
        if isinstance(stmt, ast.ClassDef) or isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        scope_nodes.append(stmt)
    collect_uses_and_new(scope_nodes, resolver, record)
    facts.record(record)
    return record


def analyze_module(tree, module, is_package, file, text, resolver, facts):
    funcs = list(function_scope(tree.body))
    if not funcs:
        return None
    record = facts.new_record(module, 'module', file, tree, [], [], [], line_count(text))
    for fn in funcs:
        analyze_function(fn, record, fn.name, None, None, resolver, facts)
    collect_uses_and_new(funcs, resolver, record)
    facts.record(record)
    return record


@functools.lru_cache(None)


def beside(root, here):
    """{name: its folder with dots}: what a script imports by a bare name, a file or a folder of its own or a higher folder.

    The folder of the script that was started is on the path of Python, so a file below it sees the same names.
    A package is imported by its full name and gets nothing here.
    """
    found = {}
    while os.path.abspath(here) != os.path.abspath(root) and not os.path.exists(os.path.join(here, '__init__.py')):
        for one in sorted(os.listdir(here)):
            full = os.path.join(here, one)
            name = one[:-3] if one.endswith('.py') else one if os.path.isdir(full) and any(x.endswith('.py') for x in os.listdir(full)) else ''
            if name and not os.path.exists(os.path.join(root, name)) and not os.path.exists(os.path.join(root, name + '.py')):
                found.setdefault(name, os.path.relpath(here, root).replace(os.sep, '.'))
        here = os.path.dirname(here)
    return found


def scan_file(root, path, facts):
    module, is_package = module_name(root, path)
    text = read_source(path)
    tree = ast.parse(text, filename=path)
    rel = os.path.relpath(path, root).replace(os.sep, '/')
    resolver = Resolver(module, is_package, tree, beside(root, os.path.dirname(path)))
    facts.signs.read(tree, module, rel, resolver)
    analyze_module(tree, module, is_package, rel, text, resolver, facts)
    for node, local_name in classes_in(tree):
        full = module + '.' + local_name if module else local_name
        analyze_class(node, full, module, rel, resolver, facts)


def main(argv):
    if len(argv) < 4:
        sys.stderr.write('usage: scan_py.py ROOT OUT DIR [DIR ...]\n')
        return 2
    root = argv[1]
    out = argv[2]
    dirs = argv[3:]
    facts = Facts(catalog_criteria())
    files = 0
    bad = []
    for path in source_files(root, dirs):
        files += 1
        try:
            scan_file(root, path, facts)
        except Exception as exc:  # a broken file is counted and named, never fatal
            rel = os.path.relpath(path, root).replace(os.sep, '/')
            bad.append(rel + ': ' + str(exc))
    facts.signs.join(facts.records)
    with open(out, 'w', encoding='utf-8') as fh:
        json.dump(facts.records, fh, ensure_ascii=False, separators=(',', ':'))
    print(f'{files} files, {len(facts.records)} classes, bad {len(bad)}')
    for one in bad[:5]:
        print(one)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
