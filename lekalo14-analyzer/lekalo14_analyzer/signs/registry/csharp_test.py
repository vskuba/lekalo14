"""Proves the registry sign on small C# sources."""


def test_csharp_dictionary_is_registry(tmp_path, found):
    text = '''
using System.Collections.Generic;
public interface IHandler { void Handle(); }
public class Registry {
    private Dictionary<string, IHandler> _handlers = new();
    public void Put(string name, IHandler handler) { _handlers[name] = handler; }
    public IHandler Get(string name) { return _handlers[name]; }
}'''
    assert found(tmp_path, {'Registry.cs': text}) == [('Registry', ['Registry'], 7)]
