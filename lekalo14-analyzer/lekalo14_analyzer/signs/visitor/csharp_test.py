"""Proves the visitor sign on small C# sources."""


def test_csharp_visitor(tmp_path, groups):
    text = '''interface IShape { void Draw(); void Accept(IVisitor v); }
        class Many : IShape { public void Draw() { } public void Accept(IVisitor v) { v.VisitMany(this); } }'''
    assert groups(tmp_path, text) == {('visitor', 'IShape', 1)}


def test_csharp_visitor_needs_itself_as_argument(tmp_path, groups):
    text = '''interface IShape { void Draw(); void Accept(IVisitor v); }
        class Many : IShape { public void Draw() { } public void Accept(IVisitor v) { v.VisitMany(other); } }'''
    assert not groups(tmp_path, text)
