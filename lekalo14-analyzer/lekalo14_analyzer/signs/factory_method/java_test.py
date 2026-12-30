"""Proves the factory_method sign on small Java sources."""
from lekalo14_analyzer.trees import scan_tree


def groups(tmp_path, lang, text):
    (tmp_path / ('a' + scan_tree.LANGUAGES[lang].ending)).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return {(g['kind'], g['name'].split('.')[-1], len(g['parts'])) for one in rows for g in one.get('groups', ())}

def test_java_factory_method(tmp_path):
    kids = ''.join('class K%d extends Top { Item make() { return new Item%d(); } }\n' % (i, i) for i in range(3))
    assert groups(tmp_path, 'java', 'abstract class Top { abstract Item make(); void run() { make().go(); } }\n' + kids) == {('factory_method', 'Top::make', 3)}


def test_java_factory_method_needs_children_that_create(tmp_path):
    kids = ''.join('class K%d extends Top { Item make() { return null; } }\n' % i for i in range(3))
    assert not groups(tmp_path, 'java', 'abstract class Top { abstract Item make(); void run() { make().go(); } }\n' + kids)
