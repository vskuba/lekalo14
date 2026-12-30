"""Proves the decorator sign on small Java sources."""
from lekalo14_analyzer.trees import scan_tree


def groups(tmp_path, lang, text):
    (tmp_path / ('a' + scan_tree.LANGUAGES[lang].ending)).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return {(g['kind'], g['name'].split('.')[-1], len(g['parts'])) for one in rows for g in one.get('groups', ())}

def test_java_decorator_wrapper(tmp_path):
    head = 'interface Shop { int sell(int a); }\n'
    wrap = 'class W implements Shop { private final Shop in; W(Shop in) { this.in = in; } public int sell(int a) { %s } }'
    body = 'log(a); return in.sell(a) + 1;'
    text = head + wrap.replace('private', 'private Map<Integer, Integer> kept; private') % body
    assert groups(tmp_path, 'java', text) == {('decorator', 'Shop', 1)}, body


def test_a_parent_in_a_tree_and_a_node_with_two_sides_are_no_wrappers(tmp_path):
    assert not groups(tmp_path, 'java', '''abstract class Node { Node up; void setUp(Node up) { this.up = up; } int deep() { return up == null ? 0 : up.deep() + 1; } }
        class Leaf extends Node { }''')
    assert not groups(tmp_path, 'java', '''interface Sum { int count(); }
        class Plus implements Sum { final Sum a; final Sum b; Plus(Sum a, Sum b) { this.a = a; this.b = b; } public int count() { return a.count() + b.count(); } }''')
