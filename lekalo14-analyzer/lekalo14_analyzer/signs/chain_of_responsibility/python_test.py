"""Tests for chain_of_responsibility/python.py: a handler that does the work itself on some way and passes the rest on"""
def test_doing_the_work_itself_and_passing_the_rest_on_is_a_chain(tmp_path, kinds_of):
    nl = '\n        '
    assert kinds_of(tmp_path / 'a', f'if x > 1:{nl}    return self.work(x){nl}return self.inner.send(x)') == ['chain_of_responsibility']
    assert kinds_of(tmp_path / 'b', 'return next(x)') == ['chain_of_responsibility']
