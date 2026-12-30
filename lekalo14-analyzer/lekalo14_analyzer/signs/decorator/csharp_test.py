"""Proves the decorator sign on small C# sources."""
from lekalo14_analyzer.trees import scan_tree


def groups(tmp_path, lang, text):
    (tmp_path / ('a' + scan_tree.LANGUAGES[lang].ending)).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return {(g['kind'], g['name'].split('.')[-1], len(g['parts'])) for one in rows for g in one.get('groups', ())}

def test_csharp_decorator_wrapper(tmp_path):
    head = 'interface IShop { int Sell(int a); }\n'
    text = head + 'class W : IShop { private readonly IShop _in; public W(IShop i) { _in = i; } public int Sell(int a) => _in.Sell(a) + 1; }'
    assert groups(tmp_path, 'cs', text) == {('decorator', 'IShop', 1)}
    assert groups(tmp_path, 'cs', head + 'class W(IShop inner) : IShop { public int Sell(int a) => inner.Sell(a); }') == {('decorator', 'IShop', 1)}


def test_csharp_decorator_needs_a_held_object(tmp_path):
    assert not groups(tmp_path, 'cs', 'interface IShop { int Sell(int a); }\nclass W : IShop { public int Sell(int a) => a; }')
