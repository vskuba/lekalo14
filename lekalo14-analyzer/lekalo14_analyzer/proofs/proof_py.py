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

SKIP_DIRS = {'.git', '.venv', '__pycache__', 'build', 'node_modules', 'tests'}


def dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return list(reversed(parts))
    return None


def last(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def count_file(tree):
    counts = collections.Counter()
    classes = {n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)}

    def origins_of(body):
        origins = {}
        for stmt in body:
            if isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Call):
                parts = dotted(stmt.value.func) or []
                for target in stmt.targets:
                    if isinstance(target, ast.Name):
                        if parts and parts[0] in ('re',):
                            origins[target.id] = 'regex'
                        elif parts and parts[0] in ('sqlite3', 'sqlalchemy', 'django', 'psycopg',
                                                    'psycopg2', 'pymysql', 'redis', 'pymongo', 'motor'):
                            origins[target.id] = 'db'
                        elif parts and parts[0] in ('requests', 'httpx', 'urllib', 'aiohttp', 'socket'):
                            origins[target.id] = 'http'
                        elif parts and parts[0] == 'logging':
                            origins[target.id] = 'log'
                        elif parts and parts[0] in ('queue', 'asyncio'):
                            origins[target.id] = 'event'
                        elif parts and parts[-1] in ('Path', 'PosixPath', 'WindowsPath'):
                            origins[target.id] = 'file'
                        elif parts and parts[0] in ('hashlib', 'hmac'):
                            origins[target.id] = 'hash'
                        elif isinstance(stmt.value.func, ast.Name) and stmt.value.func.id == 'open':
                            origins[target.id] = 'file'
            elif isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Name):
                pass
        return origins

    def visit(node, stack, origins):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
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
            local = origins_of(node.body)
            merged = dict(origins)
            merged.update(local)
            for stmt in node.body:
                visit(stmt, stack, merged)
            return
        if isinstance(node, ast.ClassDef):
            for stmt in node.body:
                visit(stmt, stack, origins)
            return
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
        elif isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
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
        elif isinstance(node, ast.Dict):
            if len(node.keys) >= 3 and all(isinstance(k, ast.Constant) for k in node.keys):
                counts['map'] += 1
        elif isinstance(node, ast.BinOp) and isinstance(
                node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow, ast.MatMult)):
            counts['calc'] += 1
        elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if stack and stack[-1] != '__init__':
                if any(isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name)
                       and t.value.id == 'self' for t in targets):
                    counts['state'] += 1
        elif isinstance(node, ast.Attribute):
            parts = dotted(node)
            if parts and len(parts) >= 2 and (parts[-2].endswith('Status') or parts[-2].endswith('State')):
                counts['status'] += 1
        elif isinstance(node, ast.Call):
            name = last(node.func)
            parts = dotted(node.func) or []
            if name in ('isinstance', 'issubclass'):
                counts['type'] += 1
            if name in ('int', 'float', 'str', 'bool', 'bytes', 'complex', 'chr', 'ord'):
                counts['cast'] += 1
            if name in ('getattr', 'setattr', 'delattr', 'hasattr', 'vars', 'globals', 'locals',
                        'eval', 'exec', '__import__', 'import_module'):
                counts['dynamic'] += 1
            if name in ('map', 'filter', 'sorted', 'reversed'):
                counts['collect'] += 1
            if name == 'sorted' or name == 'sort':
                counts['sort'] += 1
            if name in ('round', 'abs', 'max', 'min', 'sum', 'pow', 'divmod'):
                counts['calc'] += 1
            if name in ('map', 'filter'):
                pass
            if name in ('Thread', 'Process', 'Pool', 'Executor'):
                counts['thread'] += 1
            if name in ('Lock', 'RLock', 'Semaphore', 'BoundedSemaphore', 'Condition', 'acquire', 'release'):
                counts['lock'] += 1
            if name in ('Depends', 'inject'):
                counts['inject'] += 1
            if name in ('sleep', 'wait', 'pause'):
                counts['wait'] += 1
            if name in ('random', 'randint', 'choice', 'shuffle', 'sample', 'uniform',
                        'randrange', 'getrandbits', 'token_hex', 'token_urlsafe', 'uuid4'):
                counts['random'] += 1
            if name in ('int', 'float', 'str', 'bool', 'bytes', 'complex'):
                pass
            if name in ('Field', 'constr', 'validator'):
                counts['rule'] += 1
            if name in ('JsonResponse', 'json_response', 'render', 'Response'):
                counts['reply'] += 1
            if name in ('ModelForm', 'Form', 'create_form', 'handle_request'):
                counts['form'] += 1
            if name in ('url_for', 'reverse', 'redirect', 'build_url', 'generate_url', 'link_to'):
                counts['link'] += 1
            if name in ('has_permission', 'is_granted', 'is_allowed', 'check_permission',
                        'require_login', 'authenticate', 'authorize', 'permission_required',
                        'login_required'):
                counts['access'] += 1
            if name and (name.startswith(('hide', 'mask', 'sanitize', 'redact', 'obfuscate'))):
                counts['hide'] += 1
            if parts and parts[0] in ('datetime', 'time', 'calendar') and name != 'sleep':
                counts['date'] += 1
            if parts and parts[0] == 'json' and name in ('loads', 'load', 'dumps', 'dump'):
                counts['format'] += 1
            if parts and parts[0] in ('yaml', 'toml', 'pickle', 'base64') and (
                    name in ('safe_load', 'load', 'loads', 'dumps', 'dump', 'b64encode', 'b64decode')):
                counts['format'] += 1
            if parts and parts[0] == 're':
                counts['regex'] += 1
            if parts and parts[0] in ('hashlib', 'hmac', 'secrets', 'bcrypt') and name not in ('new',):
                counts['secret'] += 1
            if parts and parts[0] in ('random', 'secrets', 'uuid'):
                counts['random'] += 1
            if parts and parts[0] == 'logging' and name in ('info', 'debug', 'warning', 'warn',
                                                            'error', 'exception', 'critical', 'log'):
                counts['log'] += 1
            if isinstance(node.func, ast.Attribute):
                attr = node.func.attr
                receiver = node.func.value
                recv_kind = origins.get(receiver.id) if isinstance(receiver, ast.Name) else None
                if attr == 'get' and (len(node.args) >= 2 or any(k.arg == 'default' for k in node.keywords)):
                    counts['coalesce'] += 1
                if attr in ('split', 'rsplit', 'replace', 'strip', 'lstrip', 'rstrip', 'startswith',
                            'endswith', 'format', 'removeprefix', 'removesuffix', 'join', 'encode', 'decode'):
                    counts['text'] += 1
                if attr in ('match', 'search', 'finditer', 'findall', 'sub', 'subn', 'fullmatch') \
                        and recv_kind == 'regex':
                    counts['regex'] += 1
                if recv_kind == 'log' and attr in ('info', 'debug', 'warning', 'warn', 'error',
                                                   'exception', 'critical', 'log'):
                    counts['log'] += 1
                if recv_kind == 'http' and attr in ('get', 'post', 'put', 'delete', 'patch',
                                                   'head', 'options', 'request', 'send'):
                    counts['remote'] += 1
                if recv_kind == 'db' and attr in ('execute', 'executemany', 'fetchall', 'fetchone',
                                                  'fetchmany', 'get', 'find', 'insert', 'update',
                                                  'delete', 'save', 'commit', 'rollback', 'query', 'add',
                                                  'remove', 'all', 'filter', 'first', 'count'):
                    counts['store'] += 1
                if recv_kind == 'db' and attr in ('commit', 'rollback', 'begin', 'savepoint'):
                    counts['tx'] += 1
                if recv_kind == 'db' and attr in ('filter', 'where', 'select', 'order_by',
                                                  'exclude', 'values', 'raw'):
                    counts['sql'] += 1
                if recv_kind == 'event' and attr in ('put', 'get', 'publish', 'emit', 'dispatch'):
                    counts['event'] += 1
                if recv_kind == 'hash' and attr in ('hexdigest', 'digest'):
                    counts['secret'] += 1
                if recv_kind == 'file' and attr in ('read', 'write', 'close', 'read_text',
                                                   'write_text', 'read_bytes', 'write_bytes'):
                    counts['file'] += 1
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
                if isinstance(receiver, ast.Name) and receiver.id in ('os', 'environ') or \
                        (isinstance(receiver, ast.Attribute) and dotted(receiver) == ['os', 'environ']):
                    if attr == 'get':
                        counts['config'] += 1
                if isinstance(receiver, ast.Call):
                    rparts = dotted(receiver.func) or []
                    if rparts and rparts[-1] == 'Path' and attr in (
                            'read_text', 'write_text', 'read_bytes', 'write_bytes'):
                        counts['file'] += 1
                    if rparts and rparts[0] in ('requests', 'httpx', 'urllib', 'aiohttp') and attr == 'json':
                        pass
                if isinstance(receiver, ast.Name) and receiver.id in classes:
                    counts['static'] += 1
            if isinstance(node.func, ast.Name) and node.func.id == 'open':
                counts['file'] += 1
            if isinstance(node.func, ast.Name) and node.func.id == 'getenv':
                counts['config'] += 1
            if isinstance(node.func, ast.Name) and node.func.id in stack:
                counts['recursion'] += 1
            elif isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) \
                    and node.func.value.id in ('self', 'cls') and node.func.attr in stack:
                counts['recursion'] += 1
            if name and name[:1].isupper() and (name in classes or isinstance(node.func, ast.Attribute)
                                                and name[:1].isupper()):
                counts['new'] += 1
        for child in ast.iter_child_nodes(node):
            visit(child, stack, origins)

    for child in ast.iter_child_nodes(tree):
        visit(child, [], origins_of(tree.body))
    return counts


def files_of(root, dirs):
    found = []
    for one in dirs:
        base = os.path.join(root, one)
        if os.path.isfile(base):
            if base.endswith('.py'):
                found.append(base)
            continue
        for current, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            for name in sorted(filenames):
                if name.endswith('.py') and not name.startswith('test_') and not name.endswith('_test.py') \
                        and name != 'conftest.py':
                    found.append(os.path.join(current, name))
    return found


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
