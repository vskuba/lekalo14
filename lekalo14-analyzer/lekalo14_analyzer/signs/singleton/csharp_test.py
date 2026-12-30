"""Proves the singleton sign on small C# sources."""


def test_csharp_singleton(tmp_path, groups):
    assert groups(tmp_path, 'class Only { public static Only One { get; } = new Only(); private Only() { } }') == {('singleton', 'Only', 1)}
    assert groups(tmp_path, 'class Only { private static readonly Lazy<Only> _one = new(() => new Only()); private Only() { } }') == {('singleton', 'Only', 1)}


def test_csharp_singleton_needs_a_private_constructor(tmp_path, groups):
    assert not groups(tmp_path, 'class Only { public static Only One { get; } = new Only(); public Only() { } }')
