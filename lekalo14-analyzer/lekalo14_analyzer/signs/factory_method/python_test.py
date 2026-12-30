"""Tests for factory_method/python.py: a parent calls its own method, its children return a new object from it."""

import pytest




@pytest.fixture


def factory(scan_py):
    """The Factory Method groups of a parent and its children."""

    def run(at, body, children=3, call='return self.make()'):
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
        data, _ = scan_py(at, {'m.py': text})
        return [(g['name'], g['line'], g['parts']) for one in data for g in one.get('groups', ()) if g['kind'] == 'factory_method']

    return run


def test_factory_method(tmp_path, factory):
    """Three children return a new object from the method their parent calls."""
    assert factory(tmp_path, 'return Product()') == [('m.Creator::make', 6, ['m.Kid0', 'm.Kid1', 'm.Kid2'])]


def test_not_a_factory_method(tmp_path, factory):
    """Two children, a plain value, a parent that never calls the method."""
    assert factory(tmp_path / 'a', 'return Product()', children=2) == []
    assert factory(tmp_path / 'b', 'return str(self)') == []
    assert factory(tmp_path / 'c', 'return Product()', call='return 1') == []
