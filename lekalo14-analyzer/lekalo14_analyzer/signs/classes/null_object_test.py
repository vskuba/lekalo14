"""Proves the null object sign on small Java and C# sources."""
from lekalo14_analyzer.trees import scan_tree


def found(tmp_path, lang, files, kind='null_object'):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return [(g['name'], sorted(p.split('.')[-1] for p in g['parts']), g['line'])
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind]


def test_java_null_object(tmp_path):
    text = '''
interface Worker { boolean doWork(); String name(); }
class NullWorker implements Worker {
    public boolean doWork() { return false; }
    public String name() { return null; }
}
class RealWorker implements Worker {
    public boolean doWork() { System.out.println("work"); return true; }
    public String name() { return "real"; }
}'''
    assert found(tmp_path, 'java', {'Worker.java': text}) == [
        ('NullWorker', ['NullWorker', 'Worker'], 4)]


def test_java_giving_back_argument_is_work(tmp_path):
    text = '''
interface Worker { String echo(String s); boolean doWork(); }
class NullWorker implements Worker {
    public String echo(String s) { return s; }
    public boolean doWork() { return false; }
}
class RealWorker implements Worker {
    public String echo(String s) { return s + "!"; }
    public boolean doWork() { return true; }
}'''
    assert found(tmp_path, 'java', {'Worker.java': text}) == []


def test_csharp_null_object(tmp_path):
    text = '''
public interface IWorker { bool DoWork(); string Name(); }
public class NullWorker : IWorker {
    public bool DoWork() => false;
    public string Name() => null;
}
public class RealWorker : IWorker {
    public bool DoWork() { System.Console.WriteLine("work"); return true; }
    public string Name() => "real";
}'''
    assert found(tmp_path, 'cs', {'Worker.cs': text}) == [
        ('NullWorker', ['IWorker', 'NullWorker'], 4)]
