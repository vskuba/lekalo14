"""Tests for composite/python.py: a class that walks a held list and calls the same method on each part"""
def test_walking_a_held_list_and_calling_the_same_method_is_a_composite(tmp_path, kinds_of):
    nl = '\n        '
    assert kinds_of(tmp_path, f'for one in self.inner:{nl}    one.send(x)', given='inner: list[Mail]') == ['composite']
