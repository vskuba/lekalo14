"""Proves the proxy sign on small Java sources."""


def test_java_proxy_wrapper(tmp_path, groups):
    head = 'interface Shop { int sell(int a); }\n'
    wrap = 'class W implements Shop { private final Shop in; W(Shop in) { this.in = in; } public int sell(int a) { %s } }'
    for body in ('if (a < 0) { throw new Bad(); } return in.sell(a);',
                 'if (kept.containsKey(a)) { return kept.get(a); } return in.sell(a);'):
        text = head + wrap.replace('private', 'private Map<Integer, Integer> kept; private') % body
        assert groups(tmp_path, text) == {('proxy', 'Shop', 1)}, body
    late = 'class L implements Shop { private Shop real; public int sell(int a) { if (real == null) { real = new Far(); } return real.sell(a); } }'
    assert groups(tmp_path, head + late) == {('proxy', 'Shop', 1)}


def test_java_proxy_needs_a_held_object(tmp_path, groups):
    assert not groups(tmp_path, '''interface Shop { int sell(int a); }
        class W implements Shop { public int sell(int a) { return a * 2; } }''')
