"""Proves the strategy sign on small C# sources."""
from lekalo14_analyzer.trees import scan_tree


def groups(tmp_path, lang, text):
    (tmp_path / ('a' + scan_tree.LANGUAGES[lang].ending)).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return {(g['kind'], g['name'].split('.')[-1], len(g['parts'])) for one in rows for g in one.get('groups', ())}

def test_csharp_strategy(tmp_path):
    head = 'interface IShop { int Sell(int a); }\n'
    parts = head + ''.join('class S%d : IShop { }\n' % i for i in range(3))
    for field, body in (('Dictionary<string, IShop> _all', '_all[key].Sell(1)'), ('List<IShop> _all', '_all.First(s => s.Fits(key)).Sell(1)')):
        assert groups(tmp_path, 'cs', parts + 'class C { private readonly %s; int Run(string key) { return %s; } }' % (field, body)) == {('strategy', 'IShop', 3)}


def test_csharp_strategy_needs_a_choice(tmp_path):
    head = 'interface IShop { int Sell(int a); }\n'
    parts = head + ''.join('class S%d : IShop { }\n' % i for i in range(3))
    assert not groups(tmp_path, 'cs', parts + 'class C { private readonly List<IShop> _all; int Run(string key) { foreach (var one in _all) { one.Sell(1); } return 0; } }')
