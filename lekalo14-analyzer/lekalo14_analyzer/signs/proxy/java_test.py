"""Proves the proxy sign on small Java sources."""
from lekalo14_analyzer.trees import scan_tree


def groups(tmp_path, lang, text):
    (tmp_path / ('a' + scan_tree.LANGUAGES[lang].ending)).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return {(g['kind'], g['name'].split('.')[-1], len(g['parts'])) for one in rows for g in one.get('groups', ())}

def test_java_proxy_wrapper(tmp_path):
    head = 'interface Shop { int sell(int a); }\n'
    wrap = 'class W implements Shop { private final Shop in; W(Shop in) { this.in = in; } public int sell(int a) { %s } }'
    for body in ('if (a < 0) { throw new Bad(); } return in.sell(a);',
                 'if (kept.containsKey(a)) { return kept.get(a); } return in.sell(a);'):
        text = head + wrap.replace('private', 'private Map<Integer, Integer> kept; private') % body
        assert groups(tmp_path, 'java', text) == {('proxy', 'Shop', 1)}, body
    late = 'class L implements Shop { private Shop real; public int sell(int a) { if (real == null) { real = new Far(); } return real.sell(a); } }'
    assert groups(tmp_path, 'java', head + late) == {('proxy', 'Shop', 1)}


def test_java_proxy_needs_a_held_object(tmp_path):
    assert not groups(tmp_path, 'java', '''interface Shop { int sell(int a); }
        class W implements Shop { public int sell(int a) { return a * 2; } }''')
