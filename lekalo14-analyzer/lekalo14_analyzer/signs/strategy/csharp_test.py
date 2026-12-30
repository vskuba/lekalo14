"""Proves the strategy sign on small C# sources."""


def test_csharp_strategy(tmp_path, groups):
    head = 'interface IShop { int Sell(int a); }\n'
    parts = head + ''.join('class S%d : IShop { }\n' % i for i in range(3))
    for field, body in (('Dictionary<string, IShop> _all', '_all[key].Sell(1)'), ('List<IShop> _all', '_all.First(s => s.Fits(key)).Sell(1)')):
        assert groups(tmp_path, parts + 'class C { private readonly %s; int Run(string key) { return %s; } }' % (field, body)) == {('strategy', 'IShop', 3)}


def test_csharp_strategy_needs_a_choice(tmp_path, groups):
    head = 'interface IShop { int Sell(int a); }\n'
    parts = head + ''.join('class S%d : IShop { }\n' % i for i in range(3))
    assert not groups(tmp_path, parts + 'class C { private readonly List<IShop> _all; int Run(string key) { foreach (var one in _all) { one.Sell(1); } return 0; } }')
