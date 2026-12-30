"""Proves the factory_method sign on small C# sources."""


def test_csharp_factory_method(tmp_path, groups):
    kids = ''.join('class K%d : Top { public Item Make() { return new Item%d(); } }\n' % (i, i) for i in range(3))
    assert groups(tmp_path, 'abstract class Top { public abstract Item Make(); public void Run() { Make().Go(); } }\n' + kids) == {('factory_method', 'Top::Make', 3)}


def test_csharp_factory_method_needs_children_that_create(tmp_path, groups):
    kids = ''.join('class K%d : Top { public Item Make() { return null; } }\n' % i for i in range(3))
    assert not groups(tmp_path, 'abstract class Top { public abstract Item Make(); public void Run() { Make().Go(); } }\n' + kids)
