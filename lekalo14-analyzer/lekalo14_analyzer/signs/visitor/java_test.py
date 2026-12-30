"""Proves the visitor sign on small Java sources."""
from lekalo14_analyzer.trees import scan_tree


def groups(tmp_path, lang, text):
    (tmp_path / ('a' + scan_tree.LANGUAGES[lang].ending)).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return {(g['kind'], g['name'].split('.')[-1], len(g['parts'])) for one in rows for g in one.get('groups', ())}

def test_java_visitor(tmp_path):
    assert groups(tmp_path, 'java', '''interface Shape { void draw(); void accept(Visitor v); }
        class Many implements Shape { public void draw() { } public void accept(Visitor v) { v.visitMany(this); } }''') == {('visitor', 'Shape', 1)}


def test_java_visitor_needs_itself_as_argument(tmp_path):
    assert not groups(tmp_path, 'java', '''interface Shape { void draw(); void accept(Visitor v); }
        class Many implements Shape { public void draw() { } public void accept(Visitor v) { v.visitMany(other); } }''')
