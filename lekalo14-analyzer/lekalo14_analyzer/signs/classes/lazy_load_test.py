"""Proves the lazy load sign on small Java and C# sources."""
from lekalo14_analyzer.trees import scan_tree


def found(tmp_path, lang, files, kind='lazy_load'):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return [(g['name'], sorted(p.split('.')[-1] for p in g['parts']), g['line'])
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind]


def test_java_null_guard_is_lazy_load(tmp_path):
    text = '''
public class Service {
    private Helper helper;
    public Helper helper() {
        if (helper == null) { helper = new Helper(); }
        return helper;
    }
}
class Helper {}'''
    assert found(tmp_path, 'java', {'Service.java': text}) == [('Service', ['Service'], 4)]


def test_java_unguarded_or_throwing_is_not_lazy_load(tmp_path):
    text = '''
public class Service {
    private Helper helper;
    public Helper helper() { return helper; }
}
class Helper {}'''
    assert found(tmp_path, 'java', {'Service.java': text}) == []
    text2 = '''
public class Service {
    private Helper helper;
    public Helper helper() {
        if (helper == null) { helper = new Helper(); }
        if (helper == null) { throw new IllegalStateException(); }
        return helper;
    }
}
class Helper {}'''
    assert found(tmp_path, 'java', {'Service.java': text2}) == []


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


def test_lazy_load_copied_list_is_plain_data(tmp_path):
    text = '''
import java.util.*;
public class Runner {
    private List<Child> filtered;
    public List<Child> getFiltered() {
        if (filtered == null) {
            filtered = Collections.unmodifiableList(new ArrayList<>(getChildren()));
        }
        return filtered;
    }
    private List<Child> getChildren() { return List.of(); }
}'''
    assert found(tmp_path, 'java', {'Runner.java': text}) == []
