#!/usr/bin/env python3
"""Independent recount of the Python criteria: a second, simple ast walk.

Counts every criterion of catalog.json with 'py' in langs, by plain node and
name checks written apart from scan_py.py. Prints the reader count next to
this one, so a difference over 5 % has to be explained.
Usage: proof_py.py ROOT DIR [DIR ...]   (facts of the reader: env FACTS)
"""
import ast
import collections
import json
import os
import sys

try:
    from .walk import dotted, last, files_of
except ImportError:
    from walk import dotted, last, files_of


CALL_NAMES = (
    ('type', ('isinstance', 'issubclass')),
    ('cast', ('int', 'float', 'str', 'bool', 'bytes', 'complex', 'chr', 'ord')),
    ('dynamic', ('getattr', 'setattr', 'delattr', 'hasattr', 'vars', 'globals', 'locals',
                 'eval', 'exec', '__import__', 'import_module')),
    ('collect', ('map', 'filter', 'sorted', 'reversed')),
    ('sort', ('sorted', 'sort')),
    ('calc', ('round', 'abs', 'max', 'min', 'sum', 'pow', 'divmod')),
    ('thread', ('Thread', 'Process', 'Pool', 'Executor')),
    ('lock', ('Lock', 'RLock', 'Semaphore', 'BoundedSemaphore', 'Condition', 'acquire', 'release')),
    ('inject', ('Depends', 'inject')),
    ('wait', ('sleep', 'wait', 'pause')),
    ('random', ('random', 'randint', 'choice', 'shuffle', 'sample', 'uniform',
                'randrange', 'getrandbits', 'token_hex', 'token_urlsafe', 'uuid4')),
    ('rule', ('Field', 'constr', 'validator')),
    ('reply', ('JsonResponse', 'json_response', 'render', 'Response')),
    ('form', ('ModelForm', 'Form', 'create_form', 'handle_request')),
    ('link', ('url_for', 'reverse', 'redirect', 'build_url', 'generate_url', 'link_to')),
    ('access', ('has_permission', 'is_granted', 'is_allowed', 'check_permission',
                'require_login', 'authenticate', 'authorize', 'permission_required',
                'login_required')),
)


ORIGIN_MODULES = (
    (('re',), 'regex'),
    (('sqlite3', 'sqlalchemy', 'django', 'psycopg', 'psycopg2', 'pymysql', 'redis', 'pymongo', 'motor'), 'db'),
    (('requests', 'httpx', 'urllib', 'aiohttp', 'socket'), 'http'),
    (('logging',), 'log'),
    (('queue', 'asyncio'), 'event'),
)


def origin_kind(parts, func):
    """The kind of value a call makes, by the module it is called on."""
    for modules, kind in ORIGIN_MODULES:
        if parts and parts[0] in modules:
            return kind
    if parts and parts[-1] in ('Path', 'PosixPath', 'WindowsPath'):
        return 'file'
    if parts and parts[0] in ('hashlib', 'hmac'):
        return 'hash'
    if isinstance(func, ast.Name) and func.id == 'open':
        return 'file'
    return None


def origins_of(body):
    """The kinds of values a body assigns from calls, by variable name."""
    origins = {}
    for stmt in body:
        if isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Call):
            kind = origin_kind(dotted(stmt.value.func) or [], stmt.value.func)
            if kind is not None:
                for target in stmt.targets:
                    if isinstance(target, ast.Name):
                        origins[target.id] = kind
    return origins


def count_branch_node(node, counts):
    """Count a branch: a condition, a case, a ternary or a compound condition."""
    if isinstance(node, ast.If):
        if node.body and isinstance(node.body[0], ast.Raise):
            counts['guard'] += 1
        else:
            counts['if'] += 1
    elif isinstance(node, ast.match_case):
        if not (isinstance(node.pattern, ast.MatchAs) and node.pattern.pattern is None):
            counts['case'] += 1
    elif isinstance(node, ast.IfExp):
        counts['ternary'] += 1
    elif isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.Or):
            counts['coalesce'] += 1
        counts['logic'] += 1


def count_flow_node(node, counts):
    """Count the statements that move the flow of a function."""
    if isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
        counts['loop'] += 1
    elif isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
        counts['comprehension'] += 1
    elif isinstance(node, (ast.Yield, ast.YieldFrom)):
        counts['generator'] += 1
    elif isinstance(node, ast.ExceptHandler):
        counts['failure'] += 1
    elif isinstance(node, ast.Raise):
        counts['throw'] += 1
    elif isinstance(node, (ast.Try, ast.TryStar)):
        if node.finalbody:
            counts['finally'] += 1
    elif isinstance(node, (ast.With, ast.AsyncWith)):
        counts['context'] += 1
    elif isinstance(node, ast.Await):
        counts['async'] += 1
    elif isinstance(node, ast.Lambda):
        counts['closure'] += 1


def count_data_node(node, counts):
    """Count a data value: a map of named fields or a calculation."""
    if isinstance(node, ast.Dict):
        if len(node.keys) >= 3 and all(isinstance(k, ast.Constant) for k in node.keys):
            counts['map'] += 1
    elif isinstance(node, ast.BinOp) and isinstance(
            node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow, ast.MatMult)):
        counts['calc'] += 1


def count_state_node(node, counts, stack):
    """Count state written on self and a status or state name."""
    if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        if stack and stack[-1] != '__init__':
            if any(isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name)
                   and t.value.id == 'self' for t in targets):
                counts['state'] += 1
    elif isinstance(node, ast.Attribute):
        parts = dotted(node)
        if parts and len(parts) >= 2 and (parts[-2].endswith('Status') or parts[-2].endswith('State')):
            counts['status'] += 1


def count_named_call(counts, name):
    """Count a call by its name alone, and a hide-prefixed name."""
    if name:
        for criterion, names in CALL_NAMES:
            if name in names:
                counts[criterion] += 1
        if name.startswith(('hide', 'mask', 'sanitize', 'redact', 'obfuscate')):
            counts['hide'] += 1


MODULE_CALLS = (
    (('datetime', 'time', 'calendar'), None, 'date', 'sleep'),
    (('json',), ('loads', 'load', 'dumps', 'dump'), 'format', None),
    (('yaml', 'toml', 'pickle', 'base64'),
     ('safe_load', 'load', 'loads', 'dumps', 'dump', 'b64encode', 'b64decode'), 'format', None),
    (('re',), None, 'regex', None),
    (('hashlib', 'hmac', 'secrets', 'bcrypt'), None, 'secret', 'new'),
    (('random', 'secrets', 'uuid'), None, 'random', None),
    (('logging',), ('info', 'debug', 'warning', 'warn', 'error', 'exception', 'critical', 'log'), 'log', None),
)


def count_module_call(counts, name, parts):
    """Count a call by the module it is called on."""
    for modules, attrs, criterion, except_name in MODULE_CALLS:
        if parts and parts[0] in modules and (attrs is None or name in attrs) \
                and (except_name is None or name != except_name):
            counts[criterion] += 1


RECEIVER_CALLS = (
    ('regex', ('match', 'search', 'finditer', 'findall', 'sub', 'subn', 'fullmatch'), 'regex'),
    ('log', ('info', 'debug', 'warning', 'warn', 'error', 'exception', 'critical', 'log'), 'log'),
    ('http', ('get', 'post', 'put', 'delete', 'patch', 'head', 'options', 'request', 'send'), 'remote'),
    ('db', ('execute', 'executemany', 'fetchall', 'fetchone', 'fetchmany', 'get', 'find', 'insert',
            'update', 'delete', 'save', 'commit', 'rollback', 'query', 'add', 'remove', 'all',
            'filter', 'first', 'count'), 'store'),
    ('db', ('commit', 'rollback', 'begin', 'savepoint'), 'tx'),
    ('db', ('filter', 'where', 'select', 'order_by', 'exclude', 'values', 'raw'), 'sql'),
    ('event', ('put', 'get', 'publish', 'emit', 'dispatch'), 'event'),
    ('hash', ('hexdigest', 'digest'), 'secret'),
    ('file', ('read', 'write', 'close', 'read_text', 'write_text', 'read_bytes', 'write_bytes'), 'file'),
)


def count_receiver_call(node, counts, origins):
    """Count a method call by the kind of the value it is called on."""
    receiver = node.func.value
    recv_kind = origins.get(receiver.id) if isinstance(receiver, ast.Name) else None
    attr = node.func.attr
    for kind, attrs, criterion in RECEIVER_CALLS:
        if recv_kind == kind and attr in attrs:
            counts[criterion] += 1


def count_attribute_name_call(node, counts, classes, parts):
    """Count a method call by its name, the module of the call or a class receiver."""
    attr = node.func.attr
    receiver = node.func.value
    if attr == 'get' and (len(node.args) >= 2 or any(k.arg == 'default' for k in node.keywords)):
        counts['coalesce'] += 1
    if attr in ('split', 'rsplit', 'replace', 'strip', 'lstrip', 'rstrip', 'startswith',
                'endswith', 'format', 'removeprefix', 'removesuffix', 'join', 'encode', 'decode'):
        counts['text'] += 1
    if parts and parts[0] in ('os', 'pathlib') and attr in (
            'read_text', 'write_text', 'read_bytes', 'write_bytes', 'open', 'exists',
            'is_file', 'is_dir', 'mkdir', 'unlink', 'rename', 'listdir', 'scandir',
            'glob', 'touch', 'stat', 'chmod', 'iterdir', 'remove', 'makedirs', 'copy',
            'move', 'getsize'):
        counts['file'] += 1
    if parts and 'objects' in parts[:-1]:
        counts['orm'] += 1
        if attr in ('filter', 'where', 'select', 'order_by', 'exclude', 'values', 'raw', 'get', 'all', 'first'):
            counts['sql'] += 1
    if isinstance(receiver, ast.Name) and receiver.id in classes:
        counts['static'] += 1


def count_environment_call(node, counts):
    """Count a call on the environment and a call on a Path call result."""
    receiver = node.func.value
    if isinstance(receiver, ast.Name) and receiver.id in ('os', 'environ') or \
            (isinstance(receiver, ast.Attribute) and dotted(receiver) == ['os', 'environ']):
        if node.func.attr == 'get':
            counts['config'] += 1
    if isinstance(receiver, ast.Call):
        rparts = dotted(receiver.func) or []
        if rparts and rparts[-1] == 'Path' and node.func.attr in (
                'read_text', 'write_text', 'read_bytes', 'write_bytes'):
            counts['file'] += 1


def count_attribute_call(node, counts, classes, origins, parts):
    """Count a call on an attribute: by receiver kind, by name and by the environment."""
    count_receiver_call(node, counts, origins)
    count_attribute_name_call(node, counts, classes, parts)
    count_environment_call(node, counts)


def count_recursion_and_new(node, counts, classes, stack):
    """Count a recursive call and a new object by the name of the call."""
    name = last(node.func)
    if isinstance(node.func, ast.Name) and node.func.id in stack:
        counts['recursion'] += 1
    elif isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) \
            and node.func.value.id in ('self', 'cls') and node.func.attr in stack:
        counts['recursion'] += 1
    if name and name[:1].isupper() and (name in classes or isinstance(node.func, ast.Attribute)
                                        and name[:1].isupper()):
        counts['new'] += 1


def count_direct_call(node, counts, classes, stack):
    """Count a call by name: open, getenv, a recursive call or a new object."""
    if isinstance(node.func, ast.Name) and node.func.id == 'open':
        counts['file'] += 1
    if isinstance(node.func, ast.Name) and node.func.id == 'getenv':
        counts['config'] += 1
    count_recursion_and_new(node, counts, classes, stack)


def count_call_node(node, counts, classes, stack, origins):
    """Count one call by name, module, receiver and direct form."""
    name = last(node.func)
    parts = dotted(node.func) or []
    count_named_call(counts, name)
    count_module_call(counts, name, parts)
    if isinstance(node.func, ast.Attribute):
        count_attribute_call(node, counts, classes, origins, parts)
    count_direct_call(node, counts, classes, stack)


def visit_function(node, counts, classes, stack, origins):
    """Count a function definition and visit its body with its own origins."""
    if isinstance(node, ast.AsyncFunctionDef):
        counts['async'] += 1
    if node.decorator_list:
        counts['mark'] += 1
        for d in node.decorator_list:
            target = d.func if isinstance(d, ast.Call) else d
            if last(target) in ('route', 'get', 'post', 'put', 'delete', 'patch',
                                'head', 'options', 'websocket', 'api_route'):
                counts['route'] += 1
    stack = stack + [node.name]
    merged = dict(origins)
    merged.update(origins_of(node.body))
    for stmt in node.body:
        visit_node(stmt, counts, classes, stack, merged)


def visit_class(node, counts, classes, stack, origins):
    """Visit the body of a class with the origins of the surrounding code."""
    for stmt in node.body:
        visit_node(stmt, counts, classes, stack, origins)


def visit_node(node, counts, classes, stack, origins):
    """Count one node and visit its children, with function origins for calls."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        visit_function(node, counts, classes, stack, origins)
        return
    if isinstance(node, ast.ClassDef):
        visit_class(node, counts, classes, stack, origins)
        return
    count_branch_node(node, counts)
    count_flow_node(node, counts)
    count_data_node(node, counts)
    count_state_node(node, counts, stack)
    if isinstance(node, ast.Call):
        count_call_node(node, counts, classes, stack, origins)
    for child in ast.iter_child_nodes(node):
        visit_node(child, counts, classes, stack, origins)


def count_file(tree):
    counts = collections.Counter()
    classes = {n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)}
    origins = origins_of(tree.body)
    for child in ast.iter_child_nodes(tree):
        visit_node(child, counts, classes, [], origins)
    return counts


def main(argv):
    root, dirs = argv[1], argv[2:]
    counts = collections.Counter()
    for path in files_of(root, dirs):
        try:
            with open(path, encoding='utf-8') as fh:
                tree = ast.parse(fh.read(), filename=path)
        except (OSError, SyntaxError):
            continue
        counts.update(count_file(tree))
    if os.environ.get('FACTS') and os.path.isfile(os.environ['FACTS']):
        with open(os.environ['FACTS'], encoding='utf-8') as fh:
            records = json.load(fh)
        reader = collections.Counter()
        for record in records:
            for crit in record['crit'].values():
                for key, value in crit.items():
                    reader[key] += value
        print('criterion  reader  independent  diff')
        for key in sorted(set(reader) | set(counts)):
            r, p = reader.get(key, 0), counts.get(key, 0)
            diff = (p - r) / r * 100 if r else (0 if p == 0 else float('inf'))
            print(f'{key:12} {r:7} {p:11} {diff:+.1f}%')
        return 0
    for key in sorted(counts):
        print(key, counts[key])
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
