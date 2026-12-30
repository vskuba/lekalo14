"""Proves the composite sign on small Java sources."""
from lekalo14_analyzer.trees import scan_tree


def groups(tmp_path, lang, text):
    (tmp_path / ('a' + scan_tree.LANGUAGES[lang].ending)).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return {(g['kind'], g['name'].split('.')[-1], len(g['parts'])) for one in rows for g in one.get('groups', ())}

def test_java_composite(tmp_path):
    assert groups(tmp_path, 'java', '''interface Shape { void draw(); }
        class Many implements Shape { private List<Shape> all; public void draw() { for (Shape one : all) { one.draw(); } } }''') == {
        ('composite', 'Shape', 1)}


def test_java_composite_needs_a_loop_over_held_parts(tmp_path):
    assert not groups(tmp_path, 'java', '''interface Shape { void draw(); }
        class Many implements Shape { private List<Shape> all; public void draw() { for (Shape one : all) { one.hashCode(); } } }''')
