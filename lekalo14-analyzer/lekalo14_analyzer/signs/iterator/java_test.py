"""Proves the iterator sign on small Java sources."""
from lekalo14_analyzer.trees import scan_tree


def groups(tmp_path, lang, text):
    (tmp_path / ('a' + scan_tree.LANGUAGES[lang].ending)).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return {(g['kind'], g['name'].split('.')[-1], len(g['parts'])) for one in rows for g in one.get('groups', ())}

def test_java_iterator(tmp_path):
    assert groups(tmp_path, 'java', '''interface Shape { void draw(); }
        class Walk implements Iterator<Shape> { public boolean hasNext() { return false; } }''') == {('iterator', 'Walk', 1)}


def test_java_iterator_needs_walking_parents(tmp_path):
    assert not groups(tmp_path, 'java', 'class Walk { public boolean hasNext() { return false; } }')
