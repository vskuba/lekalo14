"""Tests for lazy_load.py: a field is checked empty, an object is made once, kept and returned."""
import json
import subprocess
import sys
import textwrap
from pathlib import Path


def groups_of(tmp_path, text):
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / 'shop.py').write_text(textwrap.dedent(text), encoding='utf-8')
    out = tmp_path / 'out.json'
    subprocess.run([sys.executable, '-m', 'lekalo14_analyzer.scan_py', str(tmp_path), str(out), '.'],
                   check=True, capture_output=True)
    return [(one['kind'], one['name'], one['parts'])
            for row in json.loads(out.read_text(encoding='utf-8')) for one in row.get('groups', ())]


def lazy(tmp_path, text):
    return [one for one in groups_of(tmp_path, text) if one[0] == 'lazy_load']


def test_lazy_load_property_and_method(tmp_path):
    source = '''
        class Selector:
            pass

        class Context:
            pass

        class Response:
            def __init__(self):
                self._cached_selector = None
                self._default_request = None

            @property
            def selector(self):
                if self._cached_selector is None:
                    selector = Selector()
                    self._cached_selector = selector
                return self._cached_selector

            def _get_request(self):
                if self._default_request is None:
                    self._default_request = Context()
                return self._default_request
    '''
    assert sorted(lazy(tmp_path, source)) == [
        ('lazy_load', 'shop.Response::_get_request', ['shop.Response']),
        ('lazy_load', 'shop.Response::selector', ['shop.Response']),
    ]


def test_lazy_load_not_caller_cache_or_plain_data(tmp_path):
    source = '''
        class Engine:
            pass

        class Handler:
            def __init__(self):
                self._engines = {}
                self._config = None

            def __getitem__(self, alias):
                try:
                    return self._engines[alias]
                except KeyError:
                    engine = Engine()
                    self._engines[alias] = engine
                    return engine

            @property
            def config(self):
                if self._config is None:
                    self._config = self.load_config()
                return self._config

            def load_config(self):
                return {}

            @property
            def cached(self):
                if self._cached is None:
                    self._cached = Engine()
                return self._cached

            @property
            def nonempty(self):
                if self._cached is not None:
                    return self._cached
                self._cached = Engine()
                return self._cached

            def by_alias(self, alias):
                if self._engines[alias] is None:
                    engine = Engine()
                    self._engines[alias] = engine
                return engine

            def begin(self):
                if self._transaction is None:
                    self._transaction = Engine()
                    return self._transaction
                else:
                    raise ValueError('already begun')

            def _do_get(self):
                if self._other:
                    raise AssertionError('checked out')
                if not self._conn:
                    self._conn = Engine()
                self._taken = True
                return self._conn
    '''
    found = lazy(tmp_path, source)
    assert all(one[1] != 'shop.Handler::__getitem__' for one in found)
    assert all(one[1] != 'shop.Handler::config' for one in found)
    assert all(one[1] != 'shop.Handler::nonempty' for one in found)
    assert all(one[1] != 'shop.Handler::by_alias' for one in found)
    assert all(one[1] != 'shop.Handler::begin' for one in found)
    assert all(one[1] != 'shop.Handler::_do_get' for one in found)
