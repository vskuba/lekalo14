"""Proves the singleton sign on small Java sources."""
from lekalo14_analyzer.trees import scan_tree


def groups(tmp_path, lang, text):
    (tmp_path / ('a' + scan_tree.LANGUAGES[lang].ending)).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return {(g['kind'], g['name'].split('.')[-1], len(g['parts'])) for one in rows for g in one.get('groups', ())}

def test_java_singleton(tmp_path):
    assert groups(tmp_path, 'java', '''class Only { private static Only one; private Only() { } static Only get() { if (one == null) { one = new Only(); } return one; } }
        class Open { private static Open one; static Open get() { one = new Open(); return one; } }''') == {
        ('singleton', 'Only', 1)}


def test_java_singleton_needs_a_private_constructor(tmp_path):
    assert not groups(tmp_path, 'java', '''class Open { private static Open one; public Open() { } static Open get() { one = new Open(); return one; } }''')
