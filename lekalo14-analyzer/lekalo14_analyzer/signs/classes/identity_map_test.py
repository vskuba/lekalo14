"""Proves the identity map sign on small Java and C# sources."""
from lekalo14_analyzer.trees import scan_tree


def found(tmp_path, lang, files, kind='identity_map'):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return [(g['name'], sorted(p.split('.')[-1] for p in g['parts']), g['line'])
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind]


def test_java_identity_map(tmp_path):
    text = '''
import java.util.*;
public class Cache {
    private Map<String, Item> cache = new HashMap<>();
    private Store store;
    public Item get(String id) {
        if (cache.containsKey(id)) { return cache.get(id); }
        Item item = store.fetch(id);
        cache.put(id, item);
        return item;
    }
}
class Store { public Item fetch(String id) { return null; } }
class Item {}'''
    assert found(tmp_path, 'java', {'Cache.java': text}) == [('Cache', ['Cache'], 6)]


def test_java_no_load_or_no_put_is_not_identity_map(tmp_path):
    text = '''
import java.util.*;
public class Cache {
    private Map<String, Item> cache = new HashMap<>();
    public Item get(String id) {
        if (cache.containsKey(id)) { return cache.get(id); }
        return new Item();
    }
}
class Item {}'''
    assert found(tmp_path, 'java', {'Cache.java': text}) == []


def test_csharp_identity_map(tmp_path):
    text = '''
using System.Collections.Generic;
public class Cache {
    private Dictionary<string, Item> _cache = new();
    private IStore _store;
    public Item Get(string id) {
        if (_cache.TryGetValue(id, out var item)) { return item; }
        item = _store.Fetch(id);
        _cache[id] = item;
        return item;
    }
}
public interface IStore { Item Fetch(string id); }
public class Item {}'''
    assert found(tmp_path, 'cs', {'Cache.cs': text}) == [('Cache', ['Cache'], 6)]
