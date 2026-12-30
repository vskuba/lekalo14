"""Proves the command sign on small C# sources."""
from lekalo14_analyzer.trees import scan_tree


def found(tmp_path, lang, files, kind='command'):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return [(g['name'], sorted(p.split('.')[-1] for p in g['parts']), g['line'])
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind]


def test_csharp_command_loop(tmp_path):
    text = '''
using System.Collections.Generic;
public interface ICommand { void Execute(); }
public class LightOn : ICommand { public LightOn(string room) {} public void Execute() {} }
public class LightOff : ICommand { public LightOff(string room) {} public void Execute() {} }
public class Invoker {
    private List<ICommand> _queue = new();
    public void Add(ICommand command) { _queue.Add(command); }
    public void RunAll() { foreach (var one in _queue) { one.Execute(); } }
}'''
    assert found(tmp_path, 'cs', {'Invoker.cs': text}) == [
        ('ICommand', ['ICommand', 'Invoker', 'LightOff', 'LightOn'], 9)]
