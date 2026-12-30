"""Proves the decorator sign on small Java sources."""


def test_java_decorator_wrapper(tmp_path, groups):
    head = 'interface Shop { int sell(int a); }\n'
    wrap = 'class W implements Shop { private final Shop in; W(Shop in) { this.in = in; } public int sell(int a) { %s } }'
    body = 'log(a); return in.sell(a) + 1;'
    text = head + wrap.replace('private', 'private Map<Integer, Integer> kept; private') % body
    assert groups(tmp_path, text) == {('decorator', 'Shop', 1)}, body


def test_a_parent_in_a_tree_and_a_node_with_two_sides_are_no_wrappers(tmp_path, groups):
    assert not groups(tmp_path, '''abstract class Node { Node up; void setUp(Node up) { this.up = up; } int deep() { return up == null ? 0 : up.deep() + 1; } }
        class Leaf extends Node { }''')
    assert not groups(tmp_path, '''interface Sum { int count(); }
        class Plus implements Sum { final Sum a; final Sum b; Plus(Sum a, Sum b) { this.a = a; this.b = b; } public int count() { return a.count() + b.count(); } }''')
