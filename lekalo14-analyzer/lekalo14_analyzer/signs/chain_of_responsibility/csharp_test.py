"""Proves the chain_of_responsibility sign on small C# sources."""
from lekalo14_analyzer.trees import scan_tree


def groups(tmp_path, lang, text):
    (tmp_path / ('a' + scan_tree.LANGUAGES[lang].ending)).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return {(g['kind'], g['name'].split('.')[-1], len(g['parts'])) for one in rows for g in one.get('groups', ())}

def test_csharp_chain_wrapper(tmp_path):
    head = 'interface IShop { int Sell(int a); }\n'
    for body in ('{ if (!Work(a)) { _in.Sell(a); } }', '{ if (a < 5) return a * 2; return _in.Sell(a); }'):
        text = head + 'class W : IShop { private readonly IShop _in; public W(IShop i) { _in = i; } public int Sell(int a) %s }' % body
        assert groups(tmp_path, 'cs', text) == {('chain_of_responsibility', 'IShop', 1)}, body


def test_csharp_chain_needs_a_held_object(tmp_path):
    assert not groups(tmp_path, 'cs', 'interface IShop { int Sell(int a); }\nclass W : IShop { public int Sell(int a) { if (a < 5) return a * 2; return 0; } }')
