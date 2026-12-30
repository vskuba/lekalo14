"""Proves the strategy sign on small Java sources."""
from lekalo14_analyzer.trees import scan_tree


def groups(tmp_path, lang, text):
    (tmp_path / ('a' + scan_tree.LANGUAGES[lang].ending)).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return {(g['kind'], g['name'].split('.')[-1], len(g['parts'])) for one in rows for g in one.get('groups', ())}

def test_java_finds_a_strategy_by_loop_stream_and_key(tmp_path):
    parts = 'interface Way { boolean fits(int a); int go(int a); }\n' + ''.join('class W%d implements Way { }\n' % i for i in range(3))
    for field, body in (('List<Way> all', 'for (Way one : all) { if (one.fits(a)) { return one.go(a); } } return 0;'),
                        ('List<Way> all', 'for (Way one : all) { if (!one.fits(a)) { continue; } return one.go(a); } return 0;'),
                        ('List<Way> all', 'return all.stream().filter(one -> one.fits(a)).findFirst().get().go(a);'),
                        ('Map<Integer, Way> all', 'return all.get(a).go(a);')):
        text = parts + 'class Choice { private final %s; Choice(X all) { } int run(int a) { %s } }' % (field, body)
        assert groups(tmp_path, 'java', text) == {('strategy', 'Way', 3)}, body
    assert not groups(tmp_path, 'java', parts + 'class All { private List<Way> all; void run(int a) { for (Way one : all) { one.go(a); } } }')
