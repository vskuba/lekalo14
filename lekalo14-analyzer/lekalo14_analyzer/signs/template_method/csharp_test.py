"""Proves the template_method sign on small C# sources."""
from lekalo14_analyzer.trees import scan_tree


def found(tmp_path, lang, files, kind='template_method'):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return [(g['name'], sorted(p.split('.')[-1] for p in g['parts']), g['line'])
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind]


def test_csharp_template_method(tmp_path):
    text = '''
public abstract class Process {
    public void Run() { Open(); Step(); Close(); }
    protected abstract void Step();
    protected virtual void Open() {}
    protected virtual void Close() {}
}
public class A : Process { protected override void Step() { System.Console.WriteLine("a"); } }
public class B : Process { protected override void Step() { System.Console.WriteLine("b"); } }'''
    assert found(tmp_path, 'cs', {'Process.cs': text}) == [
        ('Process::Run', ['A', 'B', 'Process'], 3)]
