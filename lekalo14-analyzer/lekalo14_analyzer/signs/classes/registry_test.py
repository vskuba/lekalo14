"""Proves the registry sign on small Java and C# sources."""
from lekalo14_analyzer.trees import scan_tree


def found(tmp_path, lang, files, kind='registry'):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return [(g['name'], sorted(p.split('.')[-1] for p in g['parts']), g['line'])
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind]


def test_java_map_put_and_get_is_registry(tmp_path):
    text = '''
import java.util.*;
interface Handler { void handle(); }
public class Registry {
    private Map<String, Handler> handlers = new HashMap<>();
    public void put(String name, Handler handler) { handlers.put(name, handler); }
    public Handler get(String name) { return handlers.get(name); }
}'''
    assert found(tmp_path, 'java', {'Registry.java': text}) == [('Registry', ['Registry'], 7)]


def test_java_key_read_from_the_kept_object(tmp_path):
    text = '''
import java.util.*;
public class Registry {
    private Map<String, Item> items = new HashMap<>();
    public void put(Item item) { items.put(item.getName(), item); }
    public Item get(String name) { return items.get(name); }
}
class Item { public String getName() { return ""; } public void work() {} }'''
    assert found(tmp_path, 'java', {'Registry.java': text}) == [('Registry', ['Registry'], 6)]


def test_java_no_put_no_get_or_ctor_only_is_not_registry(tmp_path):
    text = '''
import java.util.*;
interface Handler { void handle(); }
public class Registry {
    private Map<String, Handler> handlers = new HashMap<>();
    public Registry(Map<String, Handler> handlers) { this.handlers = handlers; }
    public Handler get(String name) { return handlers.get(name); }
}'''
    assert found(tmp_path, 'java', {'Registry.java': text}) == []
    text2 = text.replace('public Handler get(String name) { return handlers.get(name); }', '')
    assert found(tmp_path, 'java', {'Registry.java': text2}) == []


def test_java_int_key_and_plain_value_are_not_registry(tmp_path):
    text = '''
import java.util.*;
public class Table {
    private Map<Integer, String> values = new HashMap<>();
    public void put(Integer key, String value) { values.put(key, value); }
    public String get(Integer key) { return values.get(key); }
}'''
    assert found(tmp_path, 'java', {'Table.java': text}) == []


def test_csharp_dictionary_is_registry(tmp_path):
    text = '''
using System.Collections.Generic;
public interface IHandler { void Handle(); }
public class Registry {
    private Dictionary<string, IHandler> _handlers = new();
    public void Put(string name, IHandler handler) { _handlers[name] = handler; }
    public IHandler Get(string name) { return _handlers[name]; }
}'''
    assert found(tmp_path, 'cs', {'Registry.cs': text}) == [('Registry', ['Registry'], 7)]


def test_registry_put_and_get_private_are_own_cache(tmp_path):
    text = '''
import java.util.*;
public class Cache {
    private final Map<String, Object> store = new HashMap<>();
    private void put(String name, Object value) { store.put(name, value); }
    private Object get(String name) { return store.get(name); }
}'''
    assert found(tmp_path, 'java', {'Cache.java': text}) == []
