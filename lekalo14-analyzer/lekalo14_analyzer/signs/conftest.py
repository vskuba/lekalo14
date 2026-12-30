"""Shared helpers for the pattern tests: one scan per language, made for the file that asks.

Each fixture learns its language from the test file name (java_test.py, csharp_test.py, rust_test.py,
python_test.py) and its pattern from the folder, so a test calls found(at, files), groups(at, text) or
seen(at, text) and the helper behind it is written once, here.
"""
import json
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from lekalo14_analyzer.trees import scan_tree

# Patterns whose found() assertions also pin the file of the group.
FILE_PATTERNS = {'active_record', 'data_transfer_object', 'domain_model', 'page_controller', 'repository'}

# How seen() projects a group, by pattern: (name: 'full' or 'short', line?, parts: 'sorted', 'plain' or None).
SEEN_SHAPES = {
    'abstract_factory': ('short', True, 'sorted'),
    'active_record': ('full', False, 'sorted'),
    'adapter': ('short', True, 'plain'),
    'data_transfer_object': ('full', False, 'plain'),
    'domain_model': ('full', False, 'sorted'),
    'lazy_load': ('short', True, None),
    'null_object': ('short', False, 'plain'),
    'observer': ('short', True, 'plain'),
    'page_controller': ('full', False, 'plain'),
    'registry': ('short', True, None),
    'template_method': ('short', True, 'plain'),
}


def _here(request):
    path = getattr(request.node, 'path', None) or request.node.fspath
    return Path(path)


def _language(request):
    stem = _here(request).stem
    return {'java_test': 'java', 'csharp_test': 'cs', 'rust_test': 'rust'}.get(stem)


def _scan_tree(request, at, files, lang):
    for name, text in files.items():
        path = at / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(at), ['.'])
    assert not bad
    return rows


def _short(word):
    return word.split('.')[-1] if word else word


@pytest.fixture
def groups(request):
    """groups(at, text): the (kind, short name, parts count) set one tree-sitter source shows."""

    def run(at, text):
        at.mkdir(parents=True, exist_ok=True)
        lang = _language(request)
        rows = _scan_tree(request, at, {'a' + scan_tree.LANGUAGES[lang].ending: text}, lang)
        return {(g['kind'], _short(g['name']), len(g['parts'])) for one in rows for g in one.get('groups', ())}

    return run


@pytest.fixture
def found(request):
    """found(at, files, kind=None): the groups of one kind, as (name, sorted short parts, line) tuples.

    Patterns that assert the file get (name, sorted short parts, file, line) instead; kind defaults to the folder.
    """

    def run(at, files, kind=None):
        at.mkdir(parents=True, exist_ok=True)
        lang = _language(request)
        rows = _scan_tree(request, at, files, lang)
        kind = kind or _here(request).parent.name
        with_file = _here(request).parent.name in FILE_PATTERNS
        out = []
        for one in rows:
            for g in one.get('groups', ()):
                if g['kind'] != kind:
                    continue
                parts = sorted(_short(part) for part in g['parts'])
                out.append((g['name'], parts, g['file'], g['line']) if with_file else (g['name'], parts, g['line']))
        return out

    return run


@pytest.fixture
def seen(request):
    """seen(at, text, kind=None, name='a.rs'): the groups of one kind, projected as the pattern asserts them."""

    def run(at, text, kind=None, name='a.rs'):
        at.mkdir(parents=True, exist_ok=True)
        rows = _scan_tree(request, at, {name: text}, 'rust')
        kind = kind or _here(request).parent.name
        name_kind, with_line, parts_kind = SEEN_SHAPES[_here(request).parent.name]
        out = set()
        for one in rows:
            for g in one.get('groups', ()):
                if g['kind'] != kind:
                    continue
                row = [_short(g['name']) if name_kind == 'short' else g['name']]
                if with_line:
                    row.append(g['line'])
                if parts_kind is not None:
                    parts = [_short(part) for part in g['parts']]
                    row.append(tuple(sorted(parts) if parts_kind == 'sorted' else parts))
                out.add(tuple(row))
        return out

    return run


@pytest.fixture
def seen_src(request):
    """seen_src(at, files, kind=None): seen() over several files of one project."""

    def run(at, files, kind=None):
        at.mkdir(parents=True, exist_ok=True)
        rows = _scan_tree(request, at, files, 'rust')
        kind = kind or _here(request).parent.name
        name_kind, with_line, parts_kind = SEEN_SHAPES[_here(request).parent.name]
        out = set()
        for one in rows:
            for g in one.get('groups', ()):
                if g['kind'] != kind:
                    continue
                row = [_short(g['name']) if name_kind == 'short' else g['name']]
                if with_line:
                    row.append(g['line'])
                if parts_kind is not None:
                    parts = [_short(part) for part in g['parts']]
                    row.append(tuple(sorted(parts) if parts_kind == 'sorted' else parts))
                out.add(tuple(row))
        return out

    return run


@pytest.fixture
def scan_py():
    """scan_py(at, files, dirs=('.',)): run scan_py on small files, return (data, process)."""

    def run(at, files, dirs=('.',)):
        for rel, text in files.items():
            path = at / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(textwrap.dedent(text), encoding='utf-8')
        out = at / 'facts.json'
        proc = subprocess.run([sys.executable, '-m', 'lekalo14_analyzer.scan_py', str(at), str(out), *dirs],
                              capture_output=True, text=True)
        assert proc.returncode == 0, (proc.stdout, proc.stderr)
        return json.loads(out.read_text(encoding='utf-8')), proc

    return run


@pytest.fixture
def groups_of(scan_py):
    """groups_of(at, text): the (kind, name, parts) tuples one Python source shows."""

    def run(at, text):
        data, _ = scan_py(at, {'shop.py': text})
        return [(one['kind'], one['name'], one['parts']) for row in data for one in row.get('groups', ())]

    return run


@pytest.fixture
def kinds_of(scan_py):
    """kinds_of(at, body, base='Mail', given='inner: Mail', extra=''): the kinds a wrapper of Mail shows."""

    def run(at, body, base='Mail', given='inner: Mail', extra=''):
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
        data, _ = scan_py(at, {'m.py': text})
        return [g['kind'] for one in data for g in one.get('groups', ())]

    return run
