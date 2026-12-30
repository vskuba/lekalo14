"""Proves the chain_of_responsibility sign on small C# sources."""


def test_csharp_chain_wrapper(tmp_path, groups):
    head = 'interface IShop { int Sell(int a); }\n'
    for body in ('{ if (!Work(a)) { _in.Sell(a); } }', '{ if (a < 5) return a * 2; return _in.Sell(a); }'):
        text = head + 'class W : IShop { private readonly IShop _in; public W(IShop i) { _in = i; } public int Sell(int a) %s }' % body
        assert groups(tmp_path, text) == {('chain_of_responsibility', 'IShop', 1)}, body


def test_csharp_chain_needs_a_held_object(tmp_path, groups):
    assert not groups(tmp_path, 'interface IShop { int Sell(int a); }\nclass W : IShop { public int Sell(int a) { if (a < 5) return a * 2; return 0; } }')
