"""Proves the adapter sign on small Java sources."""


def test_java_adapter_hands_over(tmp_path, found):
    text = '''
import java.io.*;
interface Reader2 { String read(String path); }
public class FileAdapter implements Reader2 {
    private FileReader reader;
    public String read(String path) { return reader.readFile(path); }
}'''
    assert found(tmp_path, {'Adapter.java': text}) == [
        ('Reader2', ['FileAdapter', 'Reader2'], 6)]


def test_java_adapter_needs_foreign_object_and_half(tmp_path, found):
    text = '''
import java.io.*;
interface Reader2 { String read(String path); String write(String path, String data); }
public class FileAdapter implements Reader2 {
    private FileReader reader;
    public String read(String path) { return reader.readFile(path); }
    public String write(String path, String data) { return "done"; }
}'''
    # only one of two contract methods hands over: not an adapter any more
    assert found(tmp_path, {'Adapter.java': text}) == []
    both = text.replace('return "done";', 'return reader.writeFile(path, data);')
    assert found(tmp_path, {'Adapter.java': both}) == [
        ('Reader2', ['FileAdapter', 'Reader2'], 6)]
    text2 = both.replace('private FileReader reader;', 'private LocalReader reader;') \
                + 'class LocalReader { public String readFile(String path) { return ""; } public String writeFile(String path, String data) { return ""; } }'
    assert found(tmp_path, {'Adapter.java': text2}) == []  # LocalReader is a thing of this project
