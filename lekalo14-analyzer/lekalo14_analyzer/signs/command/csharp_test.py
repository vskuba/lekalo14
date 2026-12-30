"""Proves the command sign on small C# sources."""


def test_csharp_command_loop(tmp_path, found):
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
    assert found(tmp_path, {'Invoker.cs': text}) == [
        ('ICommand', ['ICommand', 'Invoker', 'LightOff', 'LightOn'], 9)]
