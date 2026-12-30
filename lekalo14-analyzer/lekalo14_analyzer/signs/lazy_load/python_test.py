"""Tests for lazy_load.py: a field is checked empty, an object is made once, kept and returned."""
import json
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest


def groups_of(tmp_path, text):
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / 'shop.py').write_text(textwrap.dedent(text), encoding='utf-8')
    out = tmp_path / 'out.json'
    subprocess.run([sys.executable, '-m', 'lekalo14_analyzer.scan_py', str(tmp_path), str(out), '.'],
                   check=True, capture_output=True)
    return [(one['kind'], one['name'], one['parts'])
            for row in json.loads(out.read_text(encoding='utf-8')) for one in row.get('groups', ())]


def lazy(tmp_path, body, more=''):
    """The methods found in one class with the given body."""
    text = 'class Client:\n    pass\n\n\nclass Shop:\n' + textwrap.indent(textwrap.dedent(body), '    ') + textwrap.dedent(more)
    return [name for kind, name, _ in groups_of(tmp_path, text) if kind == 'lazy_load']


FOUND = {
    'kept': """
        def client(self):
            if self._client is None:
                self._client = Client()
            return self._client
    """,
    'through_a_local': """
        def client(self):
            if not self._client:
                made = Client()
                self._client = made
            return self._client
    """,
    'full_first': """
        def client(self):
            if self._client is not None:
                return self._client
            self._client = Client()
            return self._client
    """,
    'made_by_a_step': """
        def client(self):
            if not hasattr(self, '_client'):
                self._client = self.fresh()
            return self._client

        def fresh(self):
            return Client()
    """,
}
NOT_FOUND = {
    'plain_data': """
        def client(self):
            if self._client is None:
                self._client = self.fresh()
            return self._client

        def fresh(self):
            return {}
    """,
    'a_key_of_the_caller': """
        def client(self, name):
            if self._clients[name] is None:
                self._clients[name] = Client()
            return self._clients[name]
    """,
    'refuses_when_full': """
        def client(self):
            if self._client is None:
                self._client = Client()
            elif self._client.busy:
                raise ValueError('busy')
            return self._client
    """,
    'raises_before': """
        def client(self):
            if self.closed:
                raise ValueError('closed')
            if self._client is None:
                self._client = Client()
            return self._client
    """,
    'not_kept': """
        def client(self):
            if self._client is None:
                return Client()
            return self._client
    """,
    'not_given': """
        def client(self):
            if self._client is None:
                self._client = Client()
            return self.other
    """,
    'every_time': """
        def client(self):
            self._client = Client()
            return self._client
    """,
    'made_when_full': """
        def client(self):
            if self._client is not None:
                self._client = Client()
            return self._client
    """,
}


@pytest.mark.parametrize('body', FOUND.values(), ids=FOUND)
def test_an_object_made_on_first_use_is_lazy_load(tmp_path, body):
    assert lazy(tmp_path, body) == ['shop.Shop::client']


@pytest.mark.parametrize('body', NOT_FOUND.values(), ids=NOT_FOUND)
def test_what_is_no_lazy_load(tmp_path, body):
    assert lazy(tmp_path, body) == []
