"""Proves the template_method sign on small C# sources."""


def test_csharp_template_method(tmp_path, found):
    text = '''
public abstract class Process {
    public void Run() { Open(); Step(); Close(); }
    protected abstract void Step();
    protected virtual void Open() {}
    protected virtual void Close() {}
}
public class A : Process { protected override void Step() { System.Console.WriteLine("a"); } }
public class B : Process { protected override void Step() { System.Console.WriteLine("b"); } }'''
    assert found(tmp_path, {'Process.cs': text}) == [
        ('Process::Run', ['A', 'B', 'Process'], 3)]
