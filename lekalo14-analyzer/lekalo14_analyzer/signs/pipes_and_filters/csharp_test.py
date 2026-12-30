"""Proves the pipes_and_filters sign on small C# sources."""


def test_csharp_pipes_and_filters(tmp_path, groups):
    parts = 'interface IStep { string Change(string a); }\n' + ''.join('class S%d : IStep { }\n' % i for i in range(3))
    text = parts + 'class Line { private List<IStep> _all; string Run(string x) { foreach (IStep s in _all) { x = s.Change(x); } return x; } }'
    assert groups(tmp_path, text) == {('pipes_and_filters', 'IStep', 3)}


def test_csharp_pipes_and_filters_need_an_assignment(tmp_path, groups):
    parts = 'interface IStep { string Change(string a); }\n' + ''.join('class S%d : IStep { }\n' % i for i in range(3))
    text = parts + 'class Line { private List<IStep> _all; string Run(string x) { foreach (IStep s in _all) { s.Change(x); } return x; } }'
    assert not groups(tmp_path, text)
