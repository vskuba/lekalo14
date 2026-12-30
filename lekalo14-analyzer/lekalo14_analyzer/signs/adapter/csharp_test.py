"""Proves the adapter sign on small C# sources."""
from lekalo14_analyzer.trees import scan_tree


def found(tmp_path, lang, files, kind='adapter'):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return [(g['name'], sorted(p.split('.')[-1] for p in g['parts']), g['line'])
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind]


def test_csharp_adapter_hands_over(tmp_path):
    text = '''
using System;
public interface IReader { string Read(string path); }
public class FileAdapter : IReader {
    private LegacyReader _reader;
    public string Read(string path) { return _reader.ReadFile(path); }
}'''
    assert found(tmp_path, 'cs', {'Adapter.cs': text}) == [
        ('IReader', ['FileAdapter', 'IReader'], 6)]
