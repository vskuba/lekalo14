"""Tests for iterator/python.py: a class that makes an iterator of itself with __iter__"""
def test_making_an_iterator_of_itself_is_an_iterator(tmp_path, kinds_of):
    assert kinds_of(tmp_path, 'pass', extra='def __iter__(self): return iter(())') == ['iterator']
