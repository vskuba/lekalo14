"""Proves the singleton sign on small C# sources."""
from lekalo14_analyzer.trees import scan_tree


def groups(tmp_path, lang, text):
    (tmp_path / ('a' + scan_tree.LANGUAGES[lang].ending)).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return {(g['kind'], g['name'].split('.')[-1], len(g['parts'])) for one in rows for g in one.get('groups', ())}

def test_csharp_singleton(tmp_path):
    assert groups(tmp_path, 'cs', 'class Only { public static Only One { get; } = new Only(); private Only() { } }') == {('singleton', 'Only', 1)}
    assert groups(tmp_path, 'cs', 'class Only { private static readonly Lazy<Only> _one = new(() => new Only()); private Only() { } }') == {('singleton', 'Only', 1)}


def test_csharp_singleton_needs_a_private_constructor(tmp_path):
    assert not groups(tmp_path, 'cs', 'class Only { public static Only One { get; } = new Only(); public Only() { } }')
