"""Tests for factory_method/python.py: a parent calls its own method, its children return a new object from it."""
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
