"""Tests for scan_py.py: small sources in strings, a real subprocess, plain pytest."""
import json
import subprocess
import sys
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent


def scan(tmp_path, files, dirs=('.',)):
    for rel, text in files.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(text), encoding='utf-8')
    out = tmp_path / 'facts.json'
    proc = subprocess.run([sys.executable, '-m', 'lekalo14_analyzer.scan_py', str(tmp_path), str(out), *dirs],
                          capture_output=True, text=True)
    assert proc.returncode == 0, (proc.stdout, proc.stderr)
    data = json.loads(out.read_text(encoding='utf-8'))
    return data, proc


def source(tmp_path, text):
    data, _ = scan(tmp_path, {'m.py': text})
    return next(r for r in data if r['name'] == 'm')


def total(record, cid):
    return sum(record['crit'].get(m, {}).get(cid, 0) for m in record['crit'])


def hit_lines(record, cid):
    return [line for hits in record['hits'].values() for name, line in hits if name == cid]


def test_module_functions(tmp_path):
    record = source(tmp_path, '''
        def first(x):
            def inner(y):
                return y
            return inner(x) + x

        def second():
            return 1

        class C:
            def method(self):
                return 2
    ''')
    assert record['kind'] == 'module'
    assert record['name'] == 'm'
    assert set(record['methods']) == {'first', 'second'}
    assert 'inner' not in record['methods']
    assert record['span']['first'][0] == 2
    assert record['lines'] > 1
    assert record['ext'] == [] and record['impl'] == []


def test_no_module_record_without_functions(tmp_path):
    data, _ = scan(tmp_path, {'m.py': 'class C:\n    pass\n', 'n.py': 'import os\n'})
    assert [r['name'] for r in data] == ['m.C']


def test_impl_filled_from_bases(tmp_path):
    data, _ = scan(tmp_path, {
        'pkg/__init__.py': '',
        'pkg/base.py': 'class Base:\n    pass\n',
        'pkg/use.py': """
            from abc import ABC, abstractmethod
            from typing import Protocol
            from pkg.base import Base as B

            class Thing(B):
                def __init__(self):
                    return None

            class I(Protocol):
                def run(self):
                    pass

            class A(ABC):
                @abstractmethod
                def run(self):
                    pass
        """,
    })
    by_name = {r['name']: r for r in data}
    assert by_name['pkg.use.Thing']['impl'] == ['pkg.base.Base']
    assert by_name['pkg.use.Thing']['ext'] == ['pkg.base.Base']
    assert by_name['pkg.use.I']['impl'] == ['typing.Protocol']
    assert by_name['pkg.use.A']['impl'] == ['abc.ABC']


def test_abstract_kinds(tmp_path):
    data, _ = scan(tmp_path, {'m.py': '''
        from abc import ABC, abstractmethod
        from typing import Protocol

        class I(Protocol):
            def run(self):
                pass

        class OnlyAbstract:
            @abstractmethod
            def run(self):
                pass

        class A(ABC):
            @abstractmethod
            def run(self):
                pass
            def concrete(self):
                return 1

        class C:
            def run(self):
                return 1
    '''})
    kinds = {r['name']: r['kind'] for r in data}
    assert kinds == {'m.I': 'interface', 'm.OnlyAbstract': 'interface',
                     'm.A': 'abstract', 'm.C': 'class'}
    assert data[0]['ext'] == ['typing.Protocol']


def test_broken_file_named_and_not_fatal(tmp_path):
    data, proc = scan(tmp_path, {'good.py': 'def f():\n    return 1\n',
                                 'broken.py': 'def f(:\n    pass\n'})
    assert [r['name'] for r in data] == ['good']
    assert '2 files' in proc.stdout and 'bad 1' in proc.stdout
    assert 'broken.py' in proc.stdout


def test_skipped_locations(tmp_path):
    data, _ = scan(tmp_path, {
        'm.py': 'def keep():\n    return 1\n',
        'm_test.py': 'def no():\n    return 1\n',
        'test_m.py': 'def no():\n    return 1\n',
        'conftest.py': 'def no():\n    return 1\n',
        'tests/t.py': 'def no():\n    return 1\n',
        '.venv/v.py': 'def no():\n    return 1\n',
        'build/b.py': 'def no():\n    return 1\n',
        'node_modules/n.py': 'def no():\n    return 1\n',
    })
    assert [r['name'] for r in data] == ['m']


def test_names_resolved_through_imports(tmp_path):
    data, _ = scan(tmp_path, {
        'pkg/__init__.py': '',
        'pkg/base.py': 'class Base:\n    pass\n',
        'pkg/use.py': '''
            from pkg.base import Base as B

            class Thing(B):
                def __init__(self, one: B):
                    self.one = one
                def make(self):
                    return Thing(self.one)
        ''',
    })
    thing = next(r for r in data if r['name'] == 'pkg.use.Thing')
    assert thing['ext'] == ['pkg.base.Base']
    assert thing['ctor'] == ['pkg.base.Base']
    assert thing['new'] == ['pkg.use.Thing']
    assert thing['uses']['pkg.base.Base'] >= 2


# One test for every criterion found by the kind of a node.
def test_criterion_if(tmp_path):
    r = source(tmp_path, 'def f(x):\n    if x:\n        return 1\n    return 0\n')
    assert total(r, 'if') == 1 and total(r, 'guard') == 0


def test_criterion_guard(tmp_path):
    r = source(tmp_path, 'def f(x):\n    if not x:\n        raise ValueError(x)\n    return x\n')
    assert total(r, 'guard') == 1 and total(r, 'if') == 0


def test_criterion_case(tmp_path):
    r = source(tmp_path, '''
        def f(x):
            match x:
                case 1:
                    return 1
                case _:
                    return 0
    ''')
    assert total(r, 'case') == 1


def test_criterion_ternary(tmp_path):
    assert total(source(tmp_path, 'def f(x):\n    return 1 if x else 0\n'), 'ternary') == 1


def test_criterion_coalesce(tmp_path):
    r = source(tmp_path, '''
        def f(x, d):
            one = x or 1
            two = d.get('k', 2)
            return one, two
    ''')
    assert total(r, 'coalesce') == 2
    assert total(r, 'logic') == 1


def test_criterion_logic(tmp_path):
    r = source(tmp_path, 'def f(x, y):\n    return x and y\n')
    assert total(r, 'logic') == 1


def test_criterion_type(tmp_path):
    r = source(tmp_path, 'def f(x):\n    return isinstance(x, int)\n')
    assert total(r, 'type') == 1


def test_criterion_loop(tmp_path):
    r = source(tmp_path, '''
        def f(xs):
            for x in xs:
                pass
            while xs:
                break
    ''')
    assert total(r, 'loop') == 2


def test_criterion_comprehension(tmp_path):
    r = source(tmp_path, '''
        def f(xs):
            a = [x for x in xs]
            b = {x for x in xs}
            c = {x: x for x in xs}
            d = (x for x in xs)
            return a, b, c, d
    ''')
    assert total(r, 'comprehension') == 4


def test_criterion_generator(tmp_path):
    r = source(tmp_path, 'def f(xs):\n    yield from xs\n')
    assert total(r, 'generator') == 1


def test_criterion_calc(tmp_path):
    r = source(tmp_path, 'def f(x):\n    return x + 1\n')
    assert total(r, 'calc') == 1


def test_criterion_failure(tmp_path):
    r = source(tmp_path, 'def f():\n    try:\n        return 1\n    except ValueError:\n        return 0\n')
    assert total(r, 'failure') == 1


def test_criterion_throw(tmp_path):
    r = source(tmp_path, 'def f():\n    raise ValueError()\n')
    assert total(r, 'throw') == 1


def test_criterion_finally(tmp_path):
    r = source(tmp_path, 'def f():\n    try:\n        return 1\n    finally:\n        pass\n')
    assert total(r, 'finally') == 1


def test_criterion_closure(tmp_path):
    r = source(tmp_path, 'def f():\n    g = lambda x: x\n    return g\n')
    assert total(r, 'closure') == 1


def test_criterion_context(tmp_path):
    r = source(tmp_path, 'def f():\n    with open("x") as fh:\n        return fh\n')
    assert total(r, 'context') == 1


def test_criterion_mark(tmp_path):
    r = source(tmp_path, 'def deco(f):\n    return f\n\n@deco\ndef f():\n    return 1\n')
    assert total(r, 'mark') == 1


def test_criterion_route(tmp_path):
    r = source(tmp_path, '''
        class App:
            def get(self, path):
                return lambda f: f
        app = App()

        @app.get('/x')
        def f():
            return 1
    ''')
    assert total(r, 'route') == 1 and total(r, 'mark') == 1


def test_criterion_recursion(tmp_path):
    data, _ = scan(tmp_path, {'m.py': '''
        class C:
            def f(self):
                return self.f()
    '''})
    r = next(x for x in data if x['name'] == 'm.C')
    assert total(r, 'recursion') == 1


def test_criterion_state(tmp_path):
    data, _ = scan(tmp_path, {'m.py': '''
        class C:
            def __init__(self):
                self.x = 1
            def set(self):
                self.x = 2
    '''})
    r = next(x for x in data if x['name'] == 'm.C')
    assert total(r, 'state') == 1
    assert r['crit'].get('__init__', {}).get('state', 0) == 0


def test_criterion_map(tmp_path):
    r = source(tmp_path, "def f():\n    return {'a': 1, 'b': 2, 'c': 3}\n")
    assert total(r, 'map') == 1


def test_criterion_cast(tmp_path):
    r = source(tmp_path, 'def f(x):\n    return int(x)\n')
    assert total(r, 'cast') == 1


def test_criterion_static(tmp_path):
    r = source(tmp_path, '''
        class C:
            @staticmethod
            def make():
                return 1
        def f():
            return C.make()
    ''')
    assert total(r, 'static') == 1


def test_criterion_dynamic(tmp_path):
    r = source(tmp_path, 'def f(obj):\n    return getattr(obj, "x")\n')
    assert total(r, 'dynamic') == 1


def test_criterion_async(tmp_path):
    r = source(tmp_path, 'async def g():\n    return 1\n\nasync def f():\n    return await g()\n')
    assert total(r, 'async') >= 2


def test_criterion_thread(tmp_path):
    r = source(tmp_path, 'import threading\n\ndef f():\n    return threading.Thread(target=f)\n')
    assert total(r, 'thread') == 1


def test_criterion_lock(tmp_path):
    r = source(tmp_path, 'import threading\n\ndef f():\n    return threading.Lock()\n')
    assert total(r, 'lock') == 1


def test_criterion_inject(tmp_path):
    r = source(tmp_path, 'def f():\n    return Depends(service)\n')
    assert total(r, 'inject') == 1


def test_criterion_orm(tmp_path):
    r = source(tmp_path, 'def f():\n    return User.objects.filter(active=True)\n')
    assert total(r, 'orm') == 1


def test_criterion_new(tmp_path):
    r = source(tmp_path, 'class C:\n    pass\n\ndef f():\n    return C()\n')
    assert total(r, 'new') == 1 and 'm.C' in r['new']


def test_regex_functions_call_and_constant(tmp_path):
    r = source(tmp_path, '''
        import logging
        from os import getenv

        class OrderStatus:
            STATUS_FAILED = 1

        def f(logger):
            one = getenv('X')
            two = logger.info('x')
            return one, two, OrderStatus.STATUS_FAILED
    ''')
    assert total(r, 'config') >= 1
    assert total(r, 'log') >= 1
    assert total(r, 'status') >= 1


def test_find_py_through_import_aliases(tmp_path):
    r = source(tmp_path, '''
        import re as r
        from json import loads

        def f(text):
            pattern = r.compile('x')
            return loads(text), r.match('x', text)
    ''')
    assert total(r, 'format') == 1
    assert total(r, 'regex') == 2  # r.compile and r.match


def test_compiled_pattern_methods_through_assignment(tmp_path):
    r = source(tmp_path, '''
        import re

        WORD = re.compile(r'\\w+')

        def f(text, other):
            one = WORD.search(text)
            two = other.match(text)
            return one, two
    ''')
    assert total(r, 'regex') == 1  # WORD.search only: compile is module-level, other.match unknown
    # a compiled pattern made inside the function counts too
    r2 = source(tmp_path, '''
        import re

        def f(text):
            pattern = re.compile(r'\\w+')
            return pattern.findall(text)
    ''')
    assert total(r2, 'regex') == 2


def test_store_only_through_database_origin(tmp_path):
    r = source(tmp_path, '''
        import sqlite3

        def f(path):
            conn = sqlite3.connect(path)
            conn.execute('select 1')
            return conn

        def g(items):
            items.remove(1)
            items.find('x')
            return items
    ''')
    assert total(r, 'store') == 2  # connect + execute


def test_remote_log_cache_only_through_their_origin(tmp_path):
    r = source(tmp_path, '''
        import logging
        import redis
        import requests

        def f():
            logger = logging.getLogger('x')
            logger.info('hi')
            client = requests.Session()
            client.get('http://example.test')
            cache = redis.Redis()
            cache.get('k')
            return logger, client, cache

        def g(obj):
            obj.info('hi')
            obj.get('k')
            return obj
    ''')
    assert total(r, 'log') == 1
    assert total(r, 'remote') == 1
    assert total(r, 'cache') == 1


def test_file_through_path_and_open(tmp_path):
    r = source(tmp_path, '''
        from pathlib import Path

        def f(path):
            data = Path(path).read_text()
            fh = open(path)
            fh.read()
            return data, fh
    ''')
    assert total(r, 'file') >= 2


PY_SAMPLES = {
    # criterion: (source that must count, source that must not)
    'if': ('def f(x):\n    if x:\n        return 1\n    return 0\n', 'def f(x):\n    return x\n'),
    'case': ('def f(x):\n    match x:\n        case 1:\n            return 1\n        case _:\n            return 0\n',
             'def f(x):\n    if x == 1:\n        return 1\n    return 0\n'),
    'ternary': ('def f(x):\n    return 1 if x else 0\n', 'def f(x):\n    return x\n'),
    'coalesce': ('def f(x):\n    return x or 1\n', 'def f(x):\n    return x\n'),
    'guard': ('def f(x):\n    if not x:\n        raise ValueError(x)\n    return x\n',
              'def f(x):\n    if x:\n        return 1\n    return 0\n'),
    'logic': ('def f(x, y):\n    return x and y\n', 'def f(x):\n    return x\n'),
    'type': ('def f(x):\n    return isinstance(x, int)\n', 'def f(x):\n    return x\n'),
    'loop': ('def f(xs):\n    for x in xs:\n        pass\n', 'def f(x):\n    return x\n'),
    'collect': ('def f(xs):\n    return list(map(str, xs))\n',
                'def f(xs):\n    return [str(x) for x in xs]\n'),
    'sort': ('def f(xs):\n    xs.sort()\n    return xs\n', 'def f(xs):\n    return xs\n'),
    'recursion': ('def f(n):\n    return f(n - 1) if n else 0\n', 'def f(x):\n    return x\n'),
    'generator': ('def f(xs):\n    yield from xs\n', 'def f(xs):\n    return iter(xs)\n'),
    'comprehension': ('def f(xs):\n    return [x for x in xs]\n',
                      'def f(xs):\n    for x in xs:\n        pass\n'),
    'map': ("def f():\n    return {'a': 1, 'b': 2, 'c': 3}\n",
            "def f():\n    return {'a': 1}\n"),
    'format': ('import json\n\ndef f(text):\n    return json.loads(text)\n',
               'def f(x):\n    return str(x)\n'),
    'regex': ("import re\n\ndef f(text):\n    return re.search('x', text)\n",
              'def f(x):\n    return x.match()\n'),
    'text': ('def f(text):\n    return text.split(",")\n', 'def f(x, y):\n    return x + y\n'),
    'cast': ('def f(x):\n    return int(x)\n', 'def f(x):\n    return x\n'),
    'calc': ('def f(x):\n    return x + 1\n', 'def f(x):\n    return x\n'),
    'date': ('import datetime\n\ndef f():\n    return datetime.datetime.now()\n',
             'import time\n\ndef f():\n    time.sleep(0)\n    return None\n'),
    'state': ('class C:\n    def set(self):\n        self.x = 1\n',
              'class C:\n    def __init__(self):\n        self.x = 1\n'),
    'failure': ('def f():\n    try:\n        return 1\n    except ValueError:\n        return 0\n',
                'def f():\n    try:\n        return 1\n    finally:\n        pass\n'),
    'throw': ('def f():\n    raise ValueError()\n', 'def f():\n    return 1\n'),
    'finally': ('def f():\n    try:\n        return 1\n    finally:\n        pass\n',
                'def f():\n    try:\n        return 1\n    except ValueError:\n        return 0\n'),
    'log': ("import logging\n\ndef f():\n    logger = logging.getLogger('x')\n    logger.info('hi')\n",
            "def f(obj):\n    obj.info('hi')\n"),
    'remote': ("import requests\n\ndef f():\n    client = requests.Session()\n    return client.get('http://x.test')\n",
               "def f(d):\n    return d.get('k')\n"),
    'store': ("import sqlite3\n\ndef f(path):\n    conn = sqlite3.connect(path)\n    return conn.execute('select 1')\n",
              'def f(items):\n    items.remove(1)\n    return items\n'),
    'sql': ('def f():\n    return User.objects.filter(active=True)\n',
            "def f(d):\n    return d.get('k')\n"),
    'file': ("from pathlib import Path\n\ndef f(path):\n    return Path(path).read_text()\n",
             'def f(x):\n    return x.read()\n'),
    'event': ('from queue import Queue\n\ndef f():\n    q = Queue()\n    q.put(1)\n    return q\n',
              "def f(obj):\n    obj.publish('x')\n"),
    'cache': ('import redis\n\ndef f():\n    cache = redis.Redis()\n    return cache.get("k")\n',
              "def f(d):\n    return d.get('k')\n"),
    'config': ("import os\n\ndef f():\n    return os.environ.get('X')\n",
               "def f(obj):\n    return obj.get('x')\n"),
    'wait': ('import time\n\ndef f():\n    time.sleep(0)\n', 'def f(x):\n    return x\n'),
    'status': ("class OrderStatus:\n    STATUS_FAILED = 1\n\ndef f():\n    return OrderStatus.STATUS_FAILED\n",
               'def f(obj):\n    return obj.STATUS\n'),
    'link': ("def f():\n    return url_for('home')\n", 'def f(obj):\n    return obj.go()\n'),
    'secret': ('import hashlib\n\ndef f(data):\n    return hashlib.sha256(data).hexdigest()\n',
               'def f(obj):\n    return obj.digest()\n'),
    'random': ('import random\n\ndef f():\n    return random.randint(1, 2)\n',
               'def f(x):\n    return x\n'),
    'access': ('def f(user):\n    return has_permission(user)\n', 'def f(obj):\n    return obj.check()\n'),
    'hide': ('def f(secret):\n    return mask(secret)\n', 'def f(obj):\n    return obj.obscure()\n'),
    'new': ('class C:\n    pass\n\ndef f():\n    return C()\n', 'def f():\n    return 1\n'),
    'closure': ('def f():\n    return lambda x: x\n', 'def f():\n    return 1\n'),
    'static': ('class C:\n    @staticmethod\n    def make():\n        return 1\n\ndef f():\n    return C.make()\n',
               'def f(obj):\n    return obj.make()\n'),
    'dynamic': ('def f(obj):\n    return getattr(obj, "x")\n', 'def f(x):\n    return x\n'),
    'mark': ('def deco(f):\n    return f\n\n@deco\ndef f():\n    return 1\n',
             'def f():\n    return 1\n'),
    'context': ('def f():\n    with open("x") as fh:\n        return fh\n',
                'def f():\n    return open("x")\n'),
    'async': ('async def f():\n    return 1\n', 'def f():\n    return 1\n'),
    'thread': ('import threading\n\ndef f():\n    return threading.Thread(target=f)\n',
               'def f(x):\n    return x\n'),
    'lock': ('import threading\n\ndef f():\n    return threading.Lock()\n', 'def f(x):\n    return x\n'),
    'tx': ("import sqlite3\n\ndef f(path):\n    conn = sqlite3.connect(path)\n    conn.commit()\n    return conn\n",
           'def f(obj):\n    obj.commit()\n    return obj\n'),
    'route': ('class App:\n    def get(self, path):\n        return lambda f: f\n\napp = App()\n\n@app.get("/x")\ndef f():\n    return 1\n',
              'def f():\n    return 1\n'),
    'reply': ('def f():\n    return JsonResponse({})\n', 'def f():\n    return 1\n'),
    'form': ('def f():\n    return ModelForm()\n', 'def f():\n    return 1\n'),
    'rule': ('def f():\n    return Field(default=1)\n', 'def f():\n    return 1\n'),
    'inject': ('def f():\n    return Depends(service)\n', 'def f():\n    return 1\n'),
    'orm': ('def f():\n    return User.objects.filter(active=True)\n',
            "def f(d):\n    return d.get('k')\n"),
}


def test_all_py_criteria_samples(tmp_path):
    import json as _json
    catalog = _json.loads((HERE / 'catalog.json').read_text(encoding='utf-8'))
    py_ids = {c['id'] for c in catalog['list'] if 'py' in c['langs']}
    assert set(PY_SAMPLES) == py_ids, (sorted(py_ids - set(PY_SAMPLES)), sorted(set(PY_SAMPLES) - py_ids))
    for cid, (positive, negative) in PY_SAMPLES.items():
        data, _ = scan(tmp_path, {'pos_%s.py' % cid: positive})
        record = next((r for r in data if r['name'].startswith('pos_%s' % cid)), None)
        assert record is not None, (cid, 'no record for positive sample')
        assert total(record, cid) >= 1, (cid, 'positive sample must count', record['crit'])
        data, _ = scan(tmp_path, {'neg_%s.py' % cid: negative})
        record = next((r for r in data if r['name'].startswith('neg_%s' % cid)), None)
        assert record is not None, (cid, 'no record for negative sample')
        assert total(record, cid) == 0, (cid, 'negative sample must not count', record['crit'])


def test_two_hash_seeds_same_bytes(tmp_path):
    src = tmp_path / 'src'
    src.mkdir()
    (src / 'm.py').write_text('def f(x):\n    return x + 1\n', encoding='utf-8')
    outs = []
    for seed in ('0', '1'):
        out = tmp_path / f'facts_{seed}.json'
        env = dict(__import__('os').environ, PYTHONHASHSEED=seed)
        proc = subprocess.run([sys.executable, '-m', 'lekalo14_analyzer.scan_py', str(src), str(out), '.'],
                              capture_output=True, text=True, env=env)
        assert proc.returncode == 0, (proc.stdout, proc.stderr)
        outs.append(out.read_bytes())
    assert outs[0] == outs[1]


def test_a_script_imports_the_file_beside_it(tmp_path):
    (tmp_path / 'one').mkdir()
    (tmp_path / 'one' / 'base.py').write_text('class Base:\n    pass\n')
    (tmp_path / 'one' / 'far.py').write_text('from base import Base\nfrom json import JSONDecoder\n\n\nclass A(Base):\n    pass\n\n\nclass B(JSONDecoder):\n    pass\n')
    out = tmp_path / 'out.json'
    subprocess.run([sys.executable, '-m', 'lekalo14_analyzer.scan_py', str(tmp_path), str(out), '.'], check=True, capture_output=True)
    at = {one['name']: one for one in json.loads(out.read_text())}
    assert at['one.far.A']['ext'] == ['one.base.Base']
    assert at['one.far.B']['ext'] == ['json.JSONDecoder']


def test_a_file_in_a_deeper_folder_imports_from_the_folder_of_the_script(tmp_path):
    (tmp_path / 'one' / 'kinds').mkdir(parents=True)
    (tmp_path / 'one' / 'base.py').write_text('class Base:\n    pass\n')
    (tmp_path / 'one' / 'kinds' / 'far.py').write_text('from base import Base\n\n\nclass A(Base):\n    pass\n')
    (tmp_path / 'one' / 'run.py').write_text('from kinds.far import A\n\n\nclass B(A):\n    pass\n')
    out = tmp_path / 'out.json'
    subprocess.run([sys.executable, '-m', 'lekalo14_analyzer.scan_py', str(tmp_path), str(out), '.'], check=True, capture_output=True)
    at = {one['name']: one for one in json.loads(out.read_text())}
    assert at['one.kinds.far.A']['ext'] == ['one.base.Base'] and at['one.run.B']['ext'] == ['one.kinds.far.A']


def groups_of(tmp_path, text):
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / 'shop.py').write_text(textwrap.dedent(text))
    out = tmp_path / 'out.json'
    subprocess.run([sys.executable, '-m', 'lekalo14_analyzer.scan_py', str(tmp_path), str(out), '.'], check=True, capture_output=True)
    return [(one['kind'], one['name'], one['parts']) for row in json.loads(out.read_text()) for one in row.get('groups', ())]


PARTS = '''
    def one(x): return x if x else 1
    def two(x): return x if x else 2
    class Three:
        def __init__(self, x): self.x = x or 3
'''
THREE = ('strategy', 'shop.TABLE', ['shop.Three', 'shop.one', 'shop.two'])


def test_a_table_of_parts_called_by_key_is_a_strategy(tmp_path):
    table = "    TABLE = {'a': one, 'b': two, 'c': Three}\n"
    assert groups_of(tmp_path, PARTS + table + '    def run(k, x): return TABLE[k](x)\n') == [THREE]
    assert groups_of(tmp_path, PARTS + table + '    def run(k, x): return TABLE.get(k, one)(x)\n') == [THREE]


def test_a_table_is_no_strategy_without_choice_call_or_three_parts(tmp_path):
    table = "    TABLE = {'a': one, 'b': two, 'c': Three}\n"
    assert groups_of(tmp_path, PARTS + table + "    def run(x): return TABLE['a'](x)\n") == []
    assert groups_of(tmp_path, PARTS + table + '    def run(k, x): return TABLE[k]\n') == []
    assert groups_of(tmp_path, PARTS + "    TABLE = {'a': one, 'b': two, 'c': one}\n    def run(k, x): return TABLE[k](x)\n") == []
    assert groups_of(tmp_path, PARTS + "    TABLE = {'a': one, 'b': two, 'c': 3, 'd': Three}\n    def run(k, x): return TABLE[k](x)\n") == []
    assert groups_of(tmp_path, PARTS + "    TABLE = {'a': int, 'b': str, 'c': len}\n    def run(k, x): return TABLE[k](x)\n") == []


RULES = """
    def size_errors(x): return [x] if x else []
    def name_errors(x): return [x] if x else []
    def _date_error(x): return [x] if x else []
    def price_errors(x): return [x] if x else []
    def note(x): return [x]
    def size_rows(x): return [x] if x else []
    def name_rows(x): return [x] if x else []
    def date_rows(x): return [x] if x else []
    def price_rows(x): return [x] if x else []
"""
FOUR = ('specification', 'shop.check', ['shop._date_error', 'shop.name_errors', 'shop.price_errors', 'shop.size_errors'])


def test_many_rules_whose_answers_go_into_one_list_are_a_specification(tmp_path):
    ways = ("found = size_errors(x)\n        found += name_errors(x)\n        found.extend(_date_error(x))\n"
            "        more = price_errors(x)\n        found.extend(more)\n        found += note(x)\n        return found",
            "return [*size_errors(x), *name_errors(x), *_date_error(x), *price_errors(x), *note(x)]",
            "return size_errors(x) + name_errors(x) + _date_error(x) + price_errors(x)")
    for body in ways[1:]:
        assert groups_of(tmp_path, RULES + f"    def check(x):\n        {body}\n") == [FOUR]
    text = RULES + "    def check(x):\n        found = []\n        found += size_errors(x)\n        " + ways[0].split('\n        ', 1)[1] + '\n'
    assert groups_of(tmp_path, text) == [FOUR]


def test_last_word():
    """Brothers may be named in the singular and in the plural."""
    from lekalo14_analyzer.signs_py import last_word
    assert {last_word(one) for one in ('a.debt_loss', '_move_losses', 'loss')} == {'loss'}
    assert {last_word(one) for one in ('box_fix', 'box_fixes')} == {'fix'}
    assert last_word('_Name_Checks') == 'check'


def test_rules_that_collect_rules_are_one_specification(tmp_path):
    more = """
    def slow_errors(x):
        return [*size_errors(x), *name_errors(x), *_date_error(x)]
    def check(x):
        return [*slow_errors(x), *price_errors(x), *old_errors(x)]
    def old_errors(x): return []
"""
    assert groups_of(tmp_path, RULES + more) == [('specification', 'shop.slow_errors', sorted([*FOUR[2], 'shop.old_errors']))]


def test_rows_of_a_report_three_rules_or_other_names_are_no_specification(tmp_path):
    for body in ("return [*size_errors(x), *name_errors(x), *_date_error(x)]",
                 "return [*size_errors(x), *name_errors(x), *_date_error(x), *note(x)]",
                 # functions that gather data judge nothing
                 "return [*size_rows(x), *name_rows(x), *date_rows(x), *price_rows(x)]",
                 "found = []\n        found.append(size_errors(x))\n        found.append(name_errors(x))\n"
                 "        found.append(_date_error(x))\n        found.append(price_errors(x))\n        return found"):
        assert groups_of(tmp_path, RULES + f"    def check(x):\n        {body}\n") == []


STEPS = """
    def trim(x, n=0): return x[n:] if x else x
    def join(x): return x if x else [1]
    def sort(x): return x if x else [2]
    def fix(x): x.append(3) if x else None
"""


def test_data_that_goes_through_three_functions_is_pipes_and_filters(tmp_path):
    three = [('pipes_and_filters', 'shop.run', ['shop.join', 'shop.sort', 'shop.trim'])]
    for body in ("x = trim(x)\n        x = join(x)\n        x = sort(x)\n        return x",
                 "x = sort(join(trim(x, 2)))\n        return x",
                 "x, bad = trim(x), 1\n        x = trim(x)\n        if bad:\n            x = join(x)\n        x = sort(x)\n        return x"):
        assert groups_of(tmp_path, STEPS + f"    def run(x):\n        {body}\n") == three
    body = "x = join(trim(x))\n        fix(x)\n        return x"
    assert groups_of(tmp_path, STEPS + f"    def run(x):\n        {body}\n") == [('pipes_and_filters', 'shop.run', ['shop.fix', 'shop.join', 'shop.trim'])]


def test_two_steps_a_choice_or_a_change_of_data_are_no_pipes(tmp_path):
    for body in ("x = trim(x)\n        x = join(x)\n        return x",
                 "y = trim(x)\n        z = join(y)\n        return sort(z)",
                 "x = str(int(len(x)))\n        return x",
                 "if x:\n            x = trim(x)\n        elif n:\n            x = join(x)\n        else:\n            x = sort(x)\n        return x",
                 "if n:\n            x = trim(x)\n            return x\n        x = join(x)\n        x = sort(x)\n        return x"):
        assert groups_of(tmp_path, STEPS + f"    def run(x, n=0):\n        {body}\n") == []


def factory(tmp_path, body, children=3, call='return self.make()'):
    """The Factory Method groups of a parent and its children."""
    text = f"""class Product:
    pass

class Creator:
    def run(self):
        {call}
    def make(self):
        raise NotImplementedError
"""
    text += ''.join(f"""
class Kid{i}(Creator):
    def make(self):
        {body}
""" for i in range(children))
    data, _ = scan(tmp_path, {'m.py': text})
    return [(g['name'], g['line'], g['parts']) for one in data for g in one.get('groups', ()) if g['kind'] == 'factory_method']


def test_factory_method(tmp_path):
    """Three children return a new object from the method their parent calls."""
    assert factory(tmp_path, 'return Product()') == [('m.Creator::make', 6, ['m.Kid0', 'm.Kid1', 'm.Kid2'])]


def test_not_a_factory_method(tmp_path):
    """Two children, a plain value, a parent that never calls the method."""
    assert factory(tmp_path / 'a', 'return Product()', children=2) == []
    assert factory(tmp_path / 'b', 'return str(self)') == []
    assert factory(tmp_path / 'c', 'return Product()', call='return 1') == []


def one_class(tmp_path, body, base='Mail', given='inner: Mail', extra=''):
    """The kinds of patterns a class shows whose method send has this body."""
    text = f"""class Mail:
    def send(self, x): ...
    def check(self, x): ...

class Wrap({base}):
    def __init__(self, {given}):
        self.inner = inner
        self.kept = dict()
    def send(self, x, next=None):
        {body}
    {extra}
"""
    data, _ = scan(tmp_path, {'m.py': text})
    return [g['kind'] for one in data for g in one.get('groups', ())]


def test_what_a_wrapper_does_with_the_call(tmp_path):
    """Always passes it on, decides about access, or works itself and passes on the rest."""
    nl = '\n        '
    for i, (body, kinds) in enumerate([
        ('return self.inner.send(x)', ['decorator']),
        (f'if not x:{nl}    raise ValueError{nl}return self.inner.send(x)', ['proxy']),
        (f'if x in self.kept:{nl}    return self.kept[x]{nl}return self.inner.send(x)', ['proxy']),
        (f'if x not in self.kept:{nl}    self.kept[x] = self.inner.send(x){nl}return self.kept[x]', ['proxy']),
        (f'if x > 1:{nl}    return self.work(x){nl}return self.inner.send(x)', ['chain_of_responsibility']),
        ('return next(x)', ['chain_of_responsibility']),
        ('return self.inner.other(x)', []),
    ]):
        assert one_class(tmp_path / str(i), body) == kinds, body


def test_other_patterns_of_one_class(tmp_path):
    """Composite, iterator, singleton, visitor; a foreign object is no wrapper."""
    nl = '\n        '
    assert one_class(tmp_path / 'a', f'for one in self.inner:{nl}    one.send(x)', given='inner: list[Mail]') == ['composite']
    assert one_class(tmp_path / 'b', 'pass', extra='def __iter__(self): return iter(())') == ['iterator']
    assert one_class(tmp_path / 'c', 'pass', extra='def accept(self, v): return v.visit_wrap(self)') == ['visitor']
    assert one_class(tmp_path / 'd', 'pass', extra=f'def __new__(cls):{nl}cls.one = object.__new__(cls){nl}return cls.one') == ['singleton']
    assert one_class(tmp_path / 'e', 'return self.inner.send(x)', base='object') == []


STATE = '''
    class DoorState:
        def open(self, door): ...

    class Closed(DoorState):
        def open(self, door):
            {change}

    class Open(DoorState):
        def open(self, door): ...

    class Locked(DoorState):
        def open(self, door): ...

    class Door:
        def __init__(self):
            self.state: DoorState = Closed()
        def open(self):
            self.state.open(self)
'''


def test_a_context_whose_state_changes_is_state(tmp_path):
    parts = ['shop.Closed', 'shop.Locked', 'shop.Open']
    assert groups_of(tmp_path / 'a', STATE.format(change='door.state = Open()')) == [('state', 'shop.DoorState', parts)]
    own = STATE.format(change='door.state = Open()').replace(
        '        def open(self):\n            self.state.open(self)',
        '        def open(self):\n            self.state = Open()\n            self.state.open(self)')
    assert groups_of(tmp_path / 'b', own) == [('state', 'shop.DoorState', parts)]
    setter = STATE.format(change='door.transition(Open())').replace(
        '        def open(self):\n            self.state.open(self)',
        '        def transition(self, state):\n            self.state = state\n        def open(self):\n            self.state.open(self)')
    assert groups_of(tmp_path / 'c', setter) == [('state', 'shop.DoorState', parts)]


def test_state_chosen_in_one_method_is_a_choice_not_a_state(tmp_path):
    choice = '''
        class DoorState:
            def open(self, door): ...

        class Closed(DoorState):
            def open(self, door): ...

        class Open(DoorState):
            def open(self, door): ...

        class Locked(DoorState):
            def open(self, door): ...

        class Door:
            def __init__(self):
                self.state: DoorState = Closed()
            def pick(self, env):
                if env:
                    self.state = Open()
                else:
                    self.state = Locked()
            def open(self):
                self.state.open(self)
    '''
    assert groups_of(tmp_path / 'a', choice) == []
    booted = choice.replace(
        '            self.state: DoorState = Closed()',
        '            self.state: DoorState = Closed()\n            self._boot(True)')
    booted = booted.replace('            def pick(self, env):', '            def _boot(self, env):')
    assert groups_of(tmp_path / 'b', booted) == []


def test_state_put_in_by_two_context_methods_is_state(tmp_path):
    two = '''
        class DoorState:
            def open(self, door): ...

        class Closed(DoorState):
            def open(self, door): ...

        class Open(DoorState):
            def open(self, door): ...

        class Locked(DoorState):
            def open(self, door): ...

        class Door:
            def __init__(self):
                self.state: DoorState = Closed()
            def open_door(self):
                self.state = Open()
            def lock_door(self):
                self.state = Locked()
            def open(self):
                self.state.open(self)
    '''
    parts = ['shop.Closed', 'shop.Locked', 'shop.Open']
    assert groups_of(tmp_path / 'a', two) == [('state', 'shop.DoorState', parts)]
    via_setter = two.replace(
        '            def open_door(self):\n                self.state = Open()\n            def lock_door(self):\n                self.state = Locked()',
        '            def transition(self, state):\n                self.state = state\n'
        '            def open_door(self):\n                self.transition(Open())\n'
        '            def lock_door(self):\n                self.transition(Locked())')
    assert groups_of(tmp_path / 'b', via_setter) == [('state', 'shop.DoorState', parts)]


def test_state_needs_three_heirs_a_change_to_another_heir_and_a_class_field(tmp_path):
    assert groups_of(tmp_path / 'a', STATE.format(change='door.state = Open()').replace('class Locked(DoorState):', 'class Locked:')) == []
    assert groups_of(tmp_path / 'b', STATE.format(change='door.state = Other()')) == []
    assert groups_of(tmp_path / 'c', STATE.format(change='door.state = door.state')) == []
    assert groups_of(tmp_path / 'd', STATE.format(change='door.name = "open"').replace('self.state: DoorState = Closed()', 'self.state = "closed"')) == []
    strategy = '''
        class Choice:
            def run(self): ...

        class One(Choice):
            def run(self): ...

        class Two(Choice):
            def run(self): ...

        class Three(Choice):
            def run(self): ...

        class Context:
            def __init__(self):
                self.choice: Choice = One()
            def run(self):
                self.choice.run()
    '''
    assert groups_of(tmp_path / 'e', strategy) == []


PROTOTYPE = '''
    import copy

    class Shape:
        def __init__(self, x):
            self.x = x
        def clone(self):
            return copy.copy(self)

    class Registry:
        def __init__(self):
            self.samples = {'a': Shape(1)}
        def make(self, key):
            return self.samples[key].clone()
'''


def test_a_copy_method_asked_from_a_kept_object_is_prototype(tmp_path):
    assert groups_of(tmp_path / 'a', PROTOTYPE) == [('prototype', 'shop.Shape::clone', ['shop.Shape'])]
    deep = PROTOTYPE.replace('copy.copy(self)', 'copy.deepcopy(self)')
    assert groups_of(tmp_path / 'b', deep) == [('prototype', 'shop.Shape::clone', ['shop.Shape'])]
    made = PROTOTYPE.replace('return copy.copy(self)', 'return type(self)(self.x)')
    assert groups_of(tmp_path / 'c', made) == [('prototype', 'shop.Shape::clone', ['shop.Shape'])]
    registry = PROTOTYPE.replace("self.samples = {'a': Shape(1)}", 'self.samples = {}').replace(
        'def make(self, key):', 'def add(self, key, shape: Shape):\n            self.samples[key] = shape\n        def make(self, key):')
    assert groups_of(tmp_path / 'd', registry) == [('prototype', 'shop.Shape::clone', ['shop.Shape'])]


def test_a_copy_named_snapshot_save_or_memento_is_a_memento_not_a_prototype(tmp_path):
    for name in ('snapshot', 'save', 'memento'):
        text = PROTOTYPE.replace('def clone(self):', f'def {name}(self):').replace(
            'return self.samples[key].clone()', f'return self.samples[key].{name}()')
        assert groups_of(tmp_path / name, text) == []


def test_copy_without_kept_object_or_with_a_changed_copy_is_no_prototype(tmp_path):
    local = PROTOTYPE.replace('return self.samples[key].clone()', 'shape = Shape(1)\n            return shape.clone()')
    assert groups_of(tmp_path / 'a', local) == []
    with_like = PROTOTYPE.replace(
        '        def clone(self):\n            return copy.copy(self)',
        '        def with_x(self, x):\n            new = copy.copy(self)\n            new.x = x\n            return new').replace(
        'return self.samples[key].clone()', 'return self.samples[key].with_x(2)')
    assert groups_of(tmp_path / 'b', with_like) == []
    no_copy = PROTOTYPE.replace('return copy.copy(self)', 'return self')
    assert groups_of(tmp_path / 'c', no_copy) == []


def test_a_file_with_calls_on_kept_objects_and_an_empty_tuple_is_read(tmp_path):
    text = """
        SHOPS: dict[str, list] = {}
        class Shop:
            def __init__(self): self.rows: dict[str, Shop] = {}
            def one(self, k, x: tuple[()] = ()): return self.rows.get(k).copy() or self.rows[k][k].copy()
        KEPT: dict[str, Shop] = {}
        def run(k): return KEPT.get(k).get(k).one(k) or KEPT[k][k].one(k)
    """
    data, proc = scan(tmp_path, {'m.py': text})
    assert 'bad 0' in proc.stdout
    assert 'm.Shop' in {one['name'] for one in data}
