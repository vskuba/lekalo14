"""Proves the visitor sign on small C# sources."""
from lekalo14_analyzer.trees import scan_tree


def groups(tmp_path, lang, text):
    (tmp_path / ('a' + scan_tree.LANGUAGES[lang].ending)).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return {(g['kind'], g['name'].split('.')[-1], len(g['parts'])) for one in rows for g in one.get('groups', ())}

def test_csharp_visitor(tmp_path):
    text = '''interface IShape { void Draw(); void Accept(IVisitor v); }
        class Many : IShape { public void Draw() { } public void Accept(IVisitor v) { v.VisitMany(this); } }'''
    assert groups(tmp_path, 'cs', text) == {('visitor', 'IShape', 1)}


def test_csharp_visitor_needs_itself_as_argument(tmp_path):
    text = '''interface IShape { void Draw(); void Accept(IVisitor v); }
        class Many : IShape { public void Draw() { } public void Accept(IVisitor v) { v.VisitMany(other); } }'''
    assert not groups(tmp_path, 'cs', text)
