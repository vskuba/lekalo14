"""Tests for singleton/python.py: a class that keeps the one object its __new__ made"""
def test_keeping_the_one_object_made_by_new_is_a_singleton(tmp_path, kinds_of):
    nl = '\n        '
    assert kinds_of(tmp_path, 'pass', extra=f'def __new__(cls):{nl}cls.one = object.__new__(cls){nl}return cls.one') == ['singleton']
