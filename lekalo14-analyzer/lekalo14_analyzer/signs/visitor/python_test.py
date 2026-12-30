"""Tests for visitor/python.py: a class that asks the visited object for a visit_* method and gives itself to it"""
import json
import subprocess
import sys
import textwrap
from pathlib import Path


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


def kinds_of(tmp_path, body, base='Mail', given='inner: Mail', extra=''):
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


def test_asking_for_a_visit_method_is_a_visitor(tmp_path):
    assert kinds_of(tmp_path, 'pass', extra='def accept(self, v): return v.visit_wrap(self)') == ['visitor']
