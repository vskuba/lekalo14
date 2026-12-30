"""Tests for visitor/python.py: a class that asks the visited object for a visit_* method and gives itself to it"""
def test_asking_for_a_visit_method_is_a_visitor(tmp_path, kinds_of):
    assert kinds_of(tmp_path, 'pass', extra='def accept(self, v): return v.visit_wrap(self)') == ['visitor']
