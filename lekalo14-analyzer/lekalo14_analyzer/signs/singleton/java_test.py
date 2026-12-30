"""Proves the singleton sign on small Java sources."""


def test_java_singleton(tmp_path, groups):
    assert groups(tmp_path, '''class Only { private static Only one; private Only() { } static Only get() { if (one == null) { one = new Only(); } return one; } }
        class Open { private static Open one; static Open get() { one = new Open(); return one; } }''') == {
        ('singleton', 'Only', 1)}


def test_java_singleton_needs_a_private_constructor(tmp_path, groups):
    assert not groups(tmp_path, '''class Open { private static Open one; public Open() { } static Open get() { one = new Open(); return one; } }''')
