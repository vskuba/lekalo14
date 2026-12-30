"""Proves the pipes_and_filters sign on small C# sources."""
from lekalo14_analyzer.trees import scan_tree


def groups(tmp_path, lang, text):
    (tmp_path / ('a' + scan_tree.LANGUAGES[lang].ending)).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return {(g['kind'], g['name'].split('.')[-1], len(g['parts'])) for one in rows for g in one.get('groups', ())}

def test_csharp_pipes_and_filters(tmp_path):
    parts = 'interface IStep { string Change(string a); }\n' + ''.join('class S%d : IStep { }\n' % i for i in range(3))
    text = parts + 'class Line { private List<IStep> _all; string Run(string x) { foreach (IStep s in _all) { x = s.Change(x); } return x; } }'
    assert groups(tmp_path, 'cs', text) == {('pipes_and_filters', 'IStep', 3)}


def test_csharp_pipes_and_filters_need_an_assignment(tmp_path):
    parts = 'interface IStep { string Change(string a); }\n' + ''.join('class S%d : IStep { }\n' % i for i in range(3))
    text = parts + 'class Line { private List<IStep> _all; string Run(string x) { foreach (IStep s in _all) { s.Change(x); } return x; } }'
    assert not groups(tmp_path, 'cs', text)
