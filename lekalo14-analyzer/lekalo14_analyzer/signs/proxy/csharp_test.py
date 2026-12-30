"""Proves the proxy sign on small C# sources."""


def test_csharp_proxy_wrapper(tmp_path, groups):
    head = 'interface IShop { int Sell(int a); }\n'
    text = head + 'class W : IShop { private readonly IShop _in; public W(IShop i) { _in = i; } public int Sell(int a) { if (a > 0) { _in.Sell(a); } } }'
    assert groups(tmp_path, text) == {('proxy', 'IShop', 1)}


def test_csharp_proxy_needs_a_held_object(tmp_path, groups):
    assert not groups(tmp_path, 'interface IShop { int Sell(int a); }\nclass W : IShop { public int Sell(int a) { return a; } }')
