"""Tests for abstract_factory.py: every step of a parent makes another kind, every child its own family."""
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


FAMILIES = """
    import abc

    class Button: pass
    class Window: pass
    class DarkButton(Button): pass
    class DarkWindow(Window): pass
    class LightButton(Button): pass
    class LightWindow(Window): pass

    class Look(abc.ABC):
        @abc.abstractmethod
        def button(self): ...

        @abc.abstractmethod
        def window(self): ...

    class Dark(Look):
        def button(self):
            return DarkButton()

        def window(self):
            made = DarkWindow()
            return made

    class Light(Look):
        def button(self):
            return LightButton()

        def window(self):
            return LightWindow()
"""
CHANGES = {
    'one_family': ('class Light(Look)', 'class Light'),
    'a_step_that_makes_nothing': ('return LightWindow()', 'return self.kept'),
    'plain_data': ('return LightWindow()', 'return {}'),
    'the_same_kind_twice': ('return LightWindow()', 'return LightButton()'),
    'the_same_classes': ('return LightWindow()', 'return DarkWindow()'),
    'one_more_step_with_work': ('def window(self): ...', 'def window(self): ...\n\n        @abc.abstractmethod\n        def close(self): ...'),
}


def factories(tmp_path, text):
    """The abstract factories of a small project."""
    return [(name, parts) for kind, name, parts in groups_of(tmp_path, text) if kind == 'abstract_factory']


def test_two_families_of_one_parent_are_abstract_factory(tmp_path):
    assert factories(tmp_path, FAMILIES) == [('shop.Look', ['shop.Dark', 'shop.Light', 'shop.Look'])]


def test_a_factory_may_first_ask_the_one_it_keeps(tmp_path):
    text = FAMILIES.replace('            return LightWindow()',
                            '            if self.real:\n                return self.real.window()\n            return LightWindow()')
    assert text != FAMILIES
    assert factories(tmp_path, text) == [('shop.Look', ['shop.Dark', 'shop.Light', 'shop.Look'])]


@pytest.mark.parametrize('old, new', CHANGES.values(), ids=CHANGES)
def test_what_is_no_abstract_factory(tmp_path, old, new):
    assert old in FAMILIES
    assert factories(tmp_path, FAMILIES.replace(old, new)) == []
