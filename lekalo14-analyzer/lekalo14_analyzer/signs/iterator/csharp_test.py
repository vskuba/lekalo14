"""Proves the iterator sign on small C# sources."""


def test_csharp_iterator(tmp_path, groups):
    assert groups(tmp_path, 'class Walk : IEnumerable<Shape> { public IEnumerator<Shape> GetEnumerator() => null; }') == {('iterator', 'Walk', 1)}


def test_csharp_iterator_needs_walking_parents(tmp_path, groups):
    assert not groups(tmp_path, 'class Walk { public bool MoveNext() => false; }')
