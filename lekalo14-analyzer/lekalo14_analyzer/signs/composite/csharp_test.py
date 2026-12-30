"""Proves the composite sign on small C# sources."""
from lekalo14_analyzer.trees import scan_tree


def groups(tmp_path, lang, text):
    (tmp_path / ('a' + scan_tree.LANGUAGES[lang].ending)).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return {(g['kind'], g['name'].split('.')[-1], len(g['parts'])) for one in rows for g in one.get('groups', ())}

def test_csharp_composite(tmp_path):
    text = '''interface IShape { void Draw(); }
        class Many : IShape { private List<IShape> _all; public void Draw() { foreach (IShape one in _all) { one.Draw(); } } }'''
    assert groups(tmp_path, 'cs', text) == {('composite', 'IShape', 1)}


def test_csharp_composite_needs_a_loop_over_held_parts(tmp_path):
    text = '''interface IShape { void Draw(); }
        class Many : IShape { private List<IShape> _all; public void Draw() { foreach (IShape one in _all) { one.GetHashCode(); } } }'''
    assert not groups(tmp_path, 'cs', text)
