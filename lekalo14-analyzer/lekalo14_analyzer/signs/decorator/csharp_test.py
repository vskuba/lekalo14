"""Proves the decorator sign on small C# sources."""


def test_csharp_decorator_wrapper(tmp_path, groups):
    head = 'interface IShop { int Sell(int a); }\n'
    text = head + 'class W : IShop { private readonly IShop _in; public W(IShop i) { _in = i; } public int Sell(int a) => _in.Sell(a) + 1; }'
    assert groups(tmp_path, text) == {('decorator', 'IShop', 1)}
    assert groups(tmp_path, head + 'class W(IShop inner) : IShop { public int Sell(int a) => inner.Sell(a); }') == {('decorator', 'IShop', 1)}


def test_csharp_decorator_needs_a_held_object(tmp_path, groups):
    assert not groups(tmp_path, 'interface IShop { int Sell(int a); }\nclass W : IShop { public int Sell(int a) => a; }')
