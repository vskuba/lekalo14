"""Proves the iterator sign on small Java sources."""


def test_java_iterator(tmp_path, groups):
    assert groups(tmp_path, '''interface Shape { void draw(); }
        class Walk implements Iterator<Shape> { public boolean hasNext() { return false; } }''') == {('iterator', 'Walk', 1)}


def test_java_iterator_needs_walking_parents(tmp_path, groups):
    assert not groups(tmp_path, 'class Walk { public boolean hasNext() { return false; } }')
