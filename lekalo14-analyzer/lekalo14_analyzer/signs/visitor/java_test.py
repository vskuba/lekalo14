"""Proves the visitor sign on small Java sources."""


def test_java_visitor(tmp_path, groups):
    assert groups(tmp_path, '''interface Shape { void draw(); void accept(Visitor v); }
        class Many implements Shape { public void draw() { } public void accept(Visitor v) { v.visitMany(this); } }''') == {('visitor', 'Shape', 1)}


def test_java_visitor_needs_itself_as_argument(tmp_path, groups):
    assert not groups(tmp_path, '''interface Shape { void draw(); void accept(Visitor v); }
        class Many implements Shape { public void draw() { } public void accept(Visitor v) { v.visitMany(other); } }''')
