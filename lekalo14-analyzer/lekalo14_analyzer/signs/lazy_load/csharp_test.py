"""Proves the lazy_load sign on small C# sources."""
from lekalo14_analyzer.trees import scan_tree


def found(tmp_path, lang, files, kind='lazy_load'):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return [(g['name'], sorted(p.split('.')[-1] for p in g['parts']), g['line'])
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind]


def test_csharp_lazy_and_null_coalescing(tmp_path):
    text = '''
using System;
public class Service {
    private Lazy<Helper> _helper = new(() => new Helper());
    public Helper Helper() { return _helper.Value; }
}
public class Helper {}'''
    assert found(tmp_path, 'cs', {'Service.cs': text}) == [('Service', ['Service'], 5)]
    text2 = '''
public class Service {
    private Helper _helper;
    public Helper Helper() { _helper ??= new Helper(); return _helper; }
}
public class Helper {}'''
    assert found(tmp_path, 'cs', {'Service.cs': text2}) == [('Service', ['Service'], 4)]


def test_lazy_load_recomputed_content_is_not_lazy(tmp_path):
    text2 = '''
public class Service {
    private Result _result;
    public Result Result() { _result ??= new Result(); _result.Refresh(); return _result; }
}
public class Result { public void Refresh() {} }'''
    assert found(tmp_path / 'cs', 'cs', {'Service.cs': text2}) == []
