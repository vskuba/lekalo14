"""Proves the pipes_and_filters sign on small Java sources."""
from lekalo14_analyzer.trees import scan_tree


def groups(tmp_path, lang, text):
    (tmp_path / ('a' + scan_tree.LANGUAGES[lang].ending)).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return {(g['kind'], g['name'].split('.')[-1], len(g['parts'])) for one in rows for g in one.get('groups', ())}

def test_java_pipes_and_filters(tmp_path):
    parts = 'interface Step { String change(String a); }\n' + ''.join('class S%d implements Step { }\n' % i for i in range(3))
    assert groups(tmp_path, 'java', parts + 'class Line { private List<Step> all; String run(String x) { for (Step s : all) { x = s.change(x); } return x; } }') == {
        ('pipes_and_filters', 'Step', 3)}


def test_java_pipes_and_filters_need_an_assignment(tmp_path):
    parts = 'interface Step { String change(String a); }\n' + ''.join('class S%d implements Step { }\n' % i for i in range(3))
    assert not groups(tmp_path, 'java', parts + 'class Line { private List<Step> all; String run(String x) { for (Step s : all) { s.change(x); } return x; } }')
