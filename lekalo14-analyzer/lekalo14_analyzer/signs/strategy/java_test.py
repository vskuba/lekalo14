"""Proves the strategy sign on small Java sources."""


def test_java_finds_a_strategy_by_loop_stream_and_key(tmp_path, groups):
    parts = 'interface Way { boolean fits(int a); int go(int a); }\n' + ''.join('class W%d implements Way { }\n' % i for i in range(3))
    for field, body in (('List<Way> all', 'for (Way one : all) { if (one.fits(a)) { return one.go(a); } } return 0;'),
                        ('List<Way> all', 'for (Way one : all) { if (!one.fits(a)) { continue; } return one.go(a); } return 0;'),
                        ('List<Way> all', 'return all.stream().filter(one -> one.fits(a)).findFirst().get().go(a);'),
                        ('Map<Integer, Way> all', 'return all.get(a).go(a);')):
        text = parts + 'class Choice { private final %s; Choice(X all) { } int run(int a) { %s } }' % (field, body)
        assert groups(tmp_path, text) == {('strategy', 'Way', 3)}, body
    assert not groups(tmp_path, parts + 'class All { private List<Way> all; void run(int a) { for (Way one : all) { one.go(a); } } }')
