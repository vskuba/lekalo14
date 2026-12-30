"""Proves the iterator sign on small C# sources."""
from lekalo14_analyzer.trees import scan_tree


def groups(tmp_path, lang, text):
    (tmp_path / ('a' + scan_tree.LANGUAGES[lang].ending)).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return {(g['kind'], g['name'].split('.')[-1], len(g['parts'])) for one in rows for g in one.get('groups', ())}

def test_csharp_iterator(tmp_path):
    assert groups(tmp_path, 'cs', 'class Walk : IEnumerable<Shape> { public IEnumerator<Shape> GetEnumerator() => null; }') == {('iterator', 'Walk', 1)}


def test_csharp_iterator_needs_walking_parents(tmp_path):
    assert not groups(tmp_path, 'cs', 'class Walk { public bool MoveNext() => false; }')
