"""Proves the registry sign on small C# sources."""
from lekalo14_analyzer.trees import scan_tree


def found(tmp_path, lang, files, kind='registry'):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return [(g['name'], sorted(p.split('.')[-1] for p in g['parts']), g['line'])
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind]


def test_csharp_dictionary_is_registry(tmp_path):
    text = '''
using System.Collections.Generic;
public interface IHandler { void Handle(); }
public class Registry {
    private Dictionary<string, IHandler> _handlers = new();
    public void Put(string name, IHandler handler) { _handlers[name] = handler; }
    public IHandler Get(string name) { return _handlers[name]; }
}'''
    assert found(tmp_path, 'cs', {'Registry.cs': text}) == [('Registry', ['Registry'], 7)]
