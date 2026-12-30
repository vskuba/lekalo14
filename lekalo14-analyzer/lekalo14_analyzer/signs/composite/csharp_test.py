"""Proves the composite sign on small C# sources."""


def test_csharp_composite(tmp_path, groups):
    text = '''interface IShape { void Draw(); }
        class Many : IShape { private List<IShape> _all; public void Draw() { foreach (IShape one in _all) { one.Draw(); } } }'''
    assert groups(tmp_path, text) == {('composite', 'IShape', 1)}


def test_csharp_composite_needs_a_loop_over_held_parts(tmp_path, groups):
    text = '''interface IShape { void Draw(); }
        class Many : IShape { private List<IShape> _all; public void Draw() { foreach (IShape one in _all) { one.GetHashCode(); } } }'''
    assert not groups(tmp_path, text)
