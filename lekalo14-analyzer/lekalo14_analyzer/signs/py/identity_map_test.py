"""Tests for identity_map.py: a map of loaded objects, one object for one id."""
import json
import subprocess
import sys
import textwrap
from pathlib import Path


def groups_of(tmp_path, text):
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / 'shop.py').write_text(textwrap.dedent(text), encoding='utf-8')
    out = tmp_path / 'out.json'
    subprocess.run([sys.executable, '-m', 'lekalo14_analyzer.scan_py', str(tmp_path), str(out), '.'],
                   check=True, capture_output=True)
    return [(one['kind'], one['name'], one['parts'])
            for row in json.loads(out.read_text(encoding='utf-8')) for one in row.get('groups', ())]


def maps(tmp_path, text):
    return [one for one in groups_of(tmp_path, text) if one[0] == 'identity_map']


def test_identity_map_lookup_load_keep(tmp_path):
    source = '''
        class Item:
            pass

        class Store:
            def __init__(self):
                self._cache = {}

            def get(self, pk):
                return Item()

            def _add_to_cache(self, item):
                self._cache[item.id] = item

            def get_for_id(self, id):
                try:
                    item = self._cache[id]
                except KeyError:
                    item = self.get(pk=id)
                    self._add_to_cache(item)
                return item

            def get_for_key(self, key):
                item = self._cache.get(key)
                if item:
                    return item
                item = self.get(pk=key)
                self._cache[key] = item
                return item

            def get_or_create_item(self, uuid):
                try:
                    return self._items[uuid], False
                except KeyError:
                    item = self._items[uuid] = self.Item(uuid)
                    return item, True
    '''
    assert sorted(maps(tmp_path, source)) == [
        ('identity_map', 'shop.Store::get_for_id', ['shop.Store']),
        ('identity_map', 'shop.Store::get_for_key', ['shop.Store']),
        ('identity_map', 'shop.Store::get_or_create_item', ['shop.Store']),
    ]


def test_identity_map_not_computed_registry_or_plain(tmp_path):
    source = '''
        class Item:
            pass

        class Store:
            def __init__(self):
                self._cache = {}

            def computed(self, key):
                item = self._cache.get(key)
                if item is None:
                    item = Item(key + 1)
                    self._cache[key] = item
                return item

            def registry(self, key):
                return self._cache[key]

            def plain(self, id):
                item = self._cache.get(id)
                if item is None:
                    item = self.get(pk=id)
                    self._cache[id] = item
                return item

            def get_for_other_key(self, id):
                item = self._cache.get(id)
                if item is None:
                    item = self.fetch(pk=id)
                    self._cache['other'] = item
                return item

            def fetch(self, pk):
                return Item()

            def load_without_return(self, id):
                item = self._cache.get(id)
                if item is None:
                    item = self.fetch(pk=id)
                    self._cache[id] = item
                return None

            def get_by_joined_key(self, name, skip):
                key = name + str(skip)
                item = self._cache.get(key)
                if item is None:
                    item = self.fetch(key)
                    self._cache[key] = item
                return item

            def get_by_joined_subscript(self, name, skip):
                key = name + str(skip)
                if key in self._cache:
                    return self._cache[key]
                item = self.fetch(key)
                self._cache[key] = item
                return item

            def fetch(self, pk):
                return Item()

            def get(self, pk):
                return {}
    '''
    assert maps(tmp_path, source) == []


def test_identity_map_helper_mixing_is_no_load(tmp_path):
    source = '''
        class Notes:
            def __init__(self):
                self.patterns = {}

            def compile(self, pattern):
                return pattern.upper()

            def make_note(self, name):
                if name in self.patterns:
                    return self.patterns[name]
                pat = self.compile(name)
                self.patterns[name] = pat
                return pat
    '''
    # a helper that computes the value from the key is no load of an object for the id
    assert maps(tmp_path, source) == []


def test_identity_map_keeps_the_loaded_object(tmp_path):
    source = '''
        class Holder:
            def __init__(self):
                self._kept = {}

            def fetch(self, id):
                return id

            def hold(self, id):
                if id in self._kept:
                    return self._kept[id]
                thing = self.fetch(id)
                self._kept[id] = id
                return thing
    '''
    # the map keeps the key, not the loaded thing: not one object per id
    assert maps(tmp_path, source) == []
