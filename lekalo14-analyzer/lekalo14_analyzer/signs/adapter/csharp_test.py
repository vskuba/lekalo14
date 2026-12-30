"""Proves the adapter sign on small C# sources."""


def test_csharp_adapter_hands_over(tmp_path, found):
    text = '''
using System;
public interface IReader { string Read(string path); }
public class FileAdapter : IReader {
    private LegacyReader _reader;
    public string Read(string path) { return _reader.ReadFile(path); }
}'''
    assert found(tmp_path, {'Adapter.cs': text}) == [
        ('IReader', ['FileAdapter', 'IReader'], 6)]
