"""Proves the chain_of_responsibility sign on small Java sources."""
from lekalo14_analyzer.trees import scan_tree


def groups(tmp_path, lang, text):
    (tmp_path / ('a' + scan_tree.LANGUAGES[lang].ending)).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return {(g['kind'], g['name'].split('.')[-1], len(g['parts'])) for one in rows for g in one.get('groups', ())}

def test_java_chain_wrapper(tmp_path):
    head = 'interface Shop { int sell(int a); }\n'
    wrap = 'class W implements Shop { private final Shop in; W(Shop in) { this.in = in; } public int sell(int a) { %s } }'
    body = 'if (a < 5) { return a * 2; } return in.sell(a);'
    text = head + wrap.replace('private', 'private Map<Integer, Integer> kept; private') % body
    assert groups(tmp_path, 'java', text) == {('chain_of_responsibility', 'Shop', 1)}, body


def test_java_links_of_one_class_make_a_chain(tmp_path):
    assert groups(tmp_path, 'java', '''abstract class Link { private Link next; static void join(Link one, Link two) { one.next = two; }
        abstract boolean check(String a); boolean checkNext(String a) { if (next == null) { return true; } return next.check(a); } }
        class Role extends Link { boolean check(String a) { return checkNext(a); } }
        class Limit extends Link { boolean check(String a) { return checkNext(a); } }''') == {('chain_of_responsibility', 'Link', 3)}


def test_java_chain_needs_a_next(tmp_path):
    assert not groups(tmp_path, 'java', '''interface Shop { int sell(int a); }
        class W implements Shop { public int sell(int a) { return a * 2; } }''')
