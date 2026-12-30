"""Tests for prototype/python.py: a copy method proved by a call on a kept object of its type."""
import json
import subprocess
import sys
import textwrap
from pathlib import Path


def groups_of(tmp_path, text):
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / 'shop.py').write_text(textwrap.dedent(text))
    out = tmp_path / 'out.json'
    subprocess.run([sys.executable, '-m', 'lekalo14_analyzer.scan_py', str(tmp_path), str(out), '.'], check=True, capture_output=True)
    return [(one['kind'], one['name'], one['parts']) for row in json.loads(out.read_text()) for one in row.get('groups', ())]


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

