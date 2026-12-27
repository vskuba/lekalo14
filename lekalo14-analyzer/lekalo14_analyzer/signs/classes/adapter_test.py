"""Proves the adapter sign on small Java and C# sources."""
from lekalo14_analyzer.trees import scan_tree


def found(tmp_path, lang, files, kind='adapter'):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return [(g['name'], sorted(p.split('.')[-1] for p in g['parts']), g['line'])
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind]


def test_java_adapter_hands_over(tmp_path):
    text = '''
import java.io.*;
interface Reader2 { String read(String path); }
public class FileAdapter implements Reader2 {
    private FileReader reader;
    public String read(String path) { return reader.readFile(path); }
}'''
    assert found(tmp_path, 'java', {'Adapter.java': text}) == [
        ('Reader2', ['FileAdapter', 'Reader2'], 6)]


def test_java_adapter_needs_foreign_object_and_half(tmp_path):
    text = '''
import java.io.*;
interface Reader2 { String read(String path); String write(String path, String data); }
public class FileAdapter implements Reader2 {
    private FileReader reader;
    public String read(String path) { return reader.readFile(path); }
    public String write(String path, String data) { return "done"; }
}'''
    # only one of two contract methods hands over: not an adapter any more
    assert found(tmp_path, 'java', {'Adapter.java': text}) == []
    both = text.replace('return "done";', 'return reader.writeFile(path, data);')
    assert found(tmp_path, 'java', {'Adapter.java': both}) == [
        ('Reader2', ['FileAdapter', 'Reader2'], 6)]
    text2 = both.replace('private FileReader reader;', 'private LocalReader reader;') \
                + 'class LocalReader { public String readFile(String path) { return ""; } public String writeFile(String path, String data) { return ""; } }'
    assert found(tmp_path, 'java', {'Adapter.java': text2}) == []  # LocalReader is a thing of this project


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
