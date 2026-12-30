"""Proves the lazy_load sign on small C# sources."""


def test_csharp_lazy_and_null_coalescing(tmp_path, found):
    text = '''
using System;
public class Service {
    private Lazy<Helper> _helper = new(() => new Helper());
    public Helper Helper() { return _helper.Value; }
}
public class Helper {}'''
    assert found(tmp_path, {'Service.cs': text}) == [('Service', ['Service'], 5)]
    text2 = '''
public class Service {
    private Helper _helper;
    public Helper Helper() { _helper ??= new Helper(); return _helper; }
}
public class Helper {}'''
    assert found(tmp_path, {'Service.cs': text2}) == [('Service', ['Service'], 4)]


def test_lazy_load_recomputed_content_is_not_lazy(tmp_path, found):
    text2 = '''
public class Service {
    private Result _result;
    public Result Result() { _result ??= new Result(); _result.Refresh(); return _result; }
}
public class Result { public void Refresh() {} }'''
    assert found(tmp_path / 'cs', {'Service.cs': text2}) == []
