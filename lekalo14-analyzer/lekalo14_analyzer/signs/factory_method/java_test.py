"""Proves the factory_method sign on small Java sources."""


def test_java_factory_method(tmp_path, groups):
    kids = ''.join('class K%d extends Top { Item make() { return new Item%d(); } }\n' % (i, i) for i in range(3))
    assert groups(tmp_path, 'abstract class Top { abstract Item make(); void run() { make().go(); } }\n' + kids) == {('factory_method', 'Top::make', 3)}


def test_java_factory_method_needs_children_that_create(tmp_path, groups):
    kids = ''.join('class K%d extends Top { Item make() { return null; } }\n' % i for i in range(3))
    assert not groups(tmp_path, 'abstract class Top { abstract Item make(); void run() { make().go(); } }\n' + kids)
