"""Proves the composite sign on small Java sources."""


def test_java_composite(tmp_path, groups):
    assert groups(tmp_path, '''interface Shape { void draw(); }
        class Many implements Shape { private List<Shape> all; public void draw() { for (Shape one : all) { one.draw(); } } }''') == {
        ('composite', 'Shape', 1)}


def test_java_composite_needs_a_loop_over_held_parts(tmp_path, groups):
    assert not groups(tmp_path, '''interface Shape { void draw(); }
        class Many implements Shape { private List<Shape> all; public void draw() { for (Shape one : all) { one.hashCode(); } } }''')
