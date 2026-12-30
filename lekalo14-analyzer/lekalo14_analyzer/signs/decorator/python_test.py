"""Tests for decorator/python.py: a wrapper that always passes the call to a held object on"""
def test_always_passing_the_call_on_is_a_decorator(tmp_path, kinds_of):
    assert kinds_of(tmp_path / 'a', 'return self.inner.send(x)') == ['decorator']
    assert kinds_of(tmp_path / 'b', 'return self.inner.other(x)') == []
    assert kinds_of(tmp_path / 'c', 'return self.inner.send(x)', base='object') == []
