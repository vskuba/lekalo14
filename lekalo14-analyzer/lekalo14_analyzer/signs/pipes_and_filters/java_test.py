"""Proves the pipes_and_filters sign on small Java sources."""


def test_java_pipes_and_filters(tmp_path, groups):
    parts = 'interface Step { String change(String a); }\n' + ''.join('class S%d implements Step { }\n' % i for i in range(3))
    assert groups(tmp_path, parts + 'class Line { private List<Step> all; String run(String x) { for (Step s : all) { x = s.change(x); } return x; } }') == {
        ('pipes_and_filters', 'Step', 3)}


def test_java_pipes_and_filters_need_an_assignment(tmp_path, groups):
    parts = 'interface Step { String change(String a); }\n' + ''.join('class S%d implements Step { }\n' % i for i in range(3))
    assert not groups(tmp_path, parts + 'class Line { private List<Step> all; String run(String x) { for (Step s : all) { s.change(x); } return x; } }')
