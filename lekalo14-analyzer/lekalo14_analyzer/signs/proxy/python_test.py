"""Tests for proxy/python.py: a wrapper that decides about access or gives what it has kept"""
def test_deciding_about_access_is_a_proxy(tmp_path, kinds_of):
    nl = '\n        '
    for i, body in enumerate((
            f'if not x:{nl}    raise ValueError{nl}return self.inner.send(x)',
            f'if x in self.kept:{nl}    return self.kept[x]{nl}return self.inner.send(x)',
            f'if x not in self.kept:{nl}    self.kept[x] = self.inner.send(x){nl}return self.kept[x]')):
        assert kinds_of(tmp_path / str(i), body) == ['proxy'], body
