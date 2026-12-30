"""Tests for registry.py: a map keeps objects under a key; one place puts a parameter in, another gives it back."""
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


def registries(tmp_path, text):
    return [one for one in groups_of(tmp_path, text) if one[0] == 'registry']


def test_registry_class_annotated_and_unannotated(tmp_path):
    source = '''
        class Service:
            pass

        class AnnotatedRegistry:
            services: dict[str, Service] = {}

            def register(self, name: str, service: Service):
                self.services[name] = service

            def lookup(self, name: str):
                return self.services.get(name)

        class UnannotatedRegistry:
            def __init__(self):
                self.store = {}

            def add(self, name, service: Service):
                self.store[name] = service

            def find(self, name):
                return self.store[name]
    '''
    assert sorted(registries(tmp_path, source), key=lambda one: one[1]) == [
        ('registry', 'shop.AnnotatedRegistry', ['shop.AnnotatedRegistry']),
        ('registry', 'shop.UnannotatedRegistry', ['shop.UnannotatedRegistry']),
    ]


def test_registry_constructor_supplied_and_function_values(tmp_path):
    source = '''
        from typing import Callable

        class Service:
            pass

        class SuppliedRegistry:
            def __init__(self, services: dict[str, Service]):
                self.services = services

            def register(self, name: str, service: Service):
                self.services[name] = service

            def lookup(self, name: str):
                return self.services[name]

        class HandlerRegistry:
            handlers: dict[str, Callable] = {}

            def register(self, name: str, handler: Callable):
                self.handlers.setdefault(name, handler)

            def lookup(self, name: str):
                return self.handlers.get(name)
    '''
    assert sorted(registries(tmp_path, source), key=lambda one: one[1]) == [
        ('registry', 'shop.HandlerRegistry', ['shop.HandlerRegistry']),
        ('registry', 'shop.SuppliedRegistry', ['shop.SuppliedRegistry']),
    ]


def test_registry_module_level_and_decorator(tmp_path):
    source = '''
        from typing import Callable

        class Service:
            pass

        ITEMS: dict[str, Service] = {}

        def put_item(name: str, item: Service):
            ITEMS[name] = item

        def get_item(name: str):
            return ITEMS[name]

        PLUGINS: dict[str, Callable] = {}

        def register(name: str):
            def decorator(func):
                PLUGINS[name] = func
                return func
            return decorator

        def get_plugin(name: str):
            return PLUGINS[name]

        HOOKS = {}

        def listen(name):
            def decorator(func):
                HOOKS[name] = func
                return func
            return decorator

        def get_hook(name):
            return HOOKS.get(name)

        @listen('start')
        def start():
            pass
    '''
    assert sorted(registries(tmp_path, source), key=lambda one: one[1]) == [
        ('registry', 'shop.HOOKS', ['shop.get_hook', 'shop.listen']),
        ('registry', 'shop.ITEMS', ['shop.get_item', 'shop.put_item']),
        ('registry', 'shop.PLUGINS', ['shop.get_plugin', 'shop.register']),
    ]


def test_registry_not_lazy_cache(tmp_path):
    source = '''
        class Service:
            def __init__(self, name):
                self.name = name

        class LazyCache:
            def __init__(self):
                self.cache: dict[str, Service] = {}

            def register(self, name: str, service: Service):
                self.cache[name] = service

            def lookup(self, name: str):
                if name not in self.cache:
                    self.cache[name] = Service(name)
                return self.cache[name]

        CACHE: dict[str, Service] = {}

        def put_cache(name: str, service: Service):
            CACHE[name] = service

        def get_cache(name: str):
            if name not in CACHE:
                CACHE[name] = Service(name)
            return CACHE[name]
    '''
    assert registries(tmp_path, source) == []


def test_registry_not_plain_data_or_incomplete(tmp_path):
    source = '''
        class Service:
            pass

        class TextMap:
            store: dict[str, str] = {}

            def put(self, name: str, text: str):
                self.store[name] = text

            def get(self, name: str):
                return self.store[name]

        class NumberMap:
            store: dict[str, int] = {}

            def put(self, name: str, number: int):
                self.store[name] = number

            def get(self, name: str):
                return self.store[name]

        class ArrayMap:
            store: dict[str, list[Service]] = {}

            def put(self, name: str, item: Service):
                self.store[name] = [item]

            def get(self, name: str):
                return self.store[name]

        class FixedKey:
            def __init__(self):
                self.store: dict[str, Service] = {}

            def put(self, service: Service):
                self.store['fixed'] = service

            def get(self, name: str):
                return self.store[name]

        class FixedValue:
            def __init__(self):
                self.current = None
                self.store: dict[str, Service] = {}

            def put(self, name: str):
                self.store[name] = self.current

            def get(self, name: str):
                return self.store[name]

        class SameMethod:
            def __init__(self):
                self.store: dict[str, Service] = {}

            def register_and_get(self, name: str, service: Service):
                self.store[name] = service
                return self.store[name]

        class NoGet:
            def __init__(self):
                self.store: dict[str, Service] = {}

            def put(self, name: str, service: Service):
                self.store[name] = service

        class NoPut:
            def __init__(self):
                self.store: dict[str, Service] = {}

            def get(self, name: str):
                return self.store[name]
    '''
    assert registries(tmp_path, source) == []


def test_registry_site_actions_and_registry(tmp_path):
    source = '''
        class Model:
            pass

        class SiteActions:
            def __init__(self):
                self._registry = {}
                self._actions = {}
                self._global_actions = self._actions.copy()

            def register(self, model: Model, admin_class=None):
                self._registry[model] = admin_class(model, self)

            def get_model_admin(self, model: Model):
                return self._registry[model]

            def add_action(self, action, name=None):
                name = name or action.__name__
                self._actions[name] = action
                self._global_actions[name] = action

            def get_action(self, name):
                return self._global_actions[name]

        class ActionSite:
            def __init__(self):
                self._global_actions = {}

            def add_action(self, action):
                name = action.__name__
                self._global_actions[name] = action

            def get_action(self, name):
                return self._global_actions[name]
    '''
    assert sorted(registries(tmp_path, source), key=lambda one: one[1]) == [
        ('registry', 'shop.ActionSite', ['shop.ActionSite']),
        ('registry', 'shop.SiteActions', ['shop.SiteActions'])]


def test_registry_kept_object_key_and_made_values(tmp_path):
    source = '''
        def bytes_to_str(value):
            return value.decode()

        class Certificate:
            def get_id(self):
                return b''

        class CertificateMap:
            def __init__(self):
                self._certs: dict[str, Certificate] = {}

            def add_cert(self, cert: Certificate):
                cert_id = bytes_to_str(cert.get_id())
                self._certs[cert_id] = cert

            def __getitem__(self, id: str):
                return self._certs[bytes_to_str(id)]

        class Task:
            name = ''

        class TaskMap(dict):
            def register(self, task):
                self[task.name] = task

        class Handler:
            pass

        class Catalog:
            def __init__(self):
                self._items: dict[str, Handler] = {}

            def add(self, key, factory):
                self._items[key] = factory(key)

            def get(self, key):
                return self._items[key]

        class FactoryMap:
            def __init__(self):
                self._items: dict[str, Handler] = {}

            def add(self, key):
                self._items[key] = Handler()

            def get(self, key):
                return self._items[key]

        class CheckedMap:
            def __init__(self):
                self._items: dict[str, object] = {}

            def add(self, key, item):
                if not isinstance(item, Handler):
                    raise TypeError
                self._items[key] = item

            def get(self, key):
                return self._items[key]
    '''
    assert sorted(registries(tmp_path, source), key=lambda one: one[1]) == [
        ('registry', 'shop.Catalog', ['shop.Catalog']),
        ('registry', 'shop.CertificateMap', ['shop.CertificateMap']),
        ('registry', 'shop.CheckedMap', ['shop.CheckedMap']),
        ('registry', 'shop.FactoryMap', ['shop.FactoryMap']),
        ('registry', 'shop.TaskMap', ['shop.TaskMap']),
    ]


def test_registry_not_dunder_sessions_cache_stats_or_queue(tmp_path):
    source = '''
        class Service:
            pass

        class Connection:
            pass

        class SettingsMap:
            def set_value(self, name: str, value: Service):
                self.__dict__[name] = value

            def get_value(self, name: str):
                return self.__dict__[name]

        class SessionBase:
            def __init__(self):
                self._session: dict[str, str] = {}

            def __setitem__(self, key: str, value: str):
                self._session[key] = value

            def __getitem__(self, key: str):
                return self._session[key]

        class LocMemCache:
            def __init__(self, name):
                self._cache = _caches.setdefault(name, {})

            def _set(self, key, value, timeout=None):
                self._cache[key] = value

            def get(self, key, default=None):
                pickled = self._cache[key]
                return pickle.loads(pickled)

        class StatsCollector:
            def __init__(self):
                self._stats: dict[str, object] = {}

            def set_value(self, key: str, value: object):
                self._stats[key] = value

            def get_value(self, key: str, default=None):
                return self._stats.get(key, default)

        class ConnectionPool:
            def __init__(self):
                self._connections: dict[str, Connection] = {}
                self._pending: dict[str, list[Connection]] = {}

            def put_connection(self, key: str, connection: Connection):
                self._connections[key] = connection

            def get_connection(self, key: str):
                self._pending.pop(key, None)
                return self._connections[key]
    '''
    assert registries(tmp_path, source) == []


def test_registry_alias_of_plain_data_is_no_proof(tmp_path):
    (tmp_path / 'shop').mkdir(parents=True, exist_ok=True)
    (tmp_path / 'shop' / '__init__.py').write_text('', encoding='utf-8')
    (tmp_path / 'shop' / 'kinds.py').write_text('AnyValue = str\n', encoding='utf-8')
    (tmp_path / 'shop' / 'store.py').write_text(textwrap.dedent('''
        from shop import kinds

        class Bag:
            def __init__(self):
                self._dict: dict[str, kinds.AnyValue] = {}

            def put(self, key: str, value: kinds.AnyValue) -> None:
                self._dict[key] = value

            def get(self, key: str) -> kinds.AnyValue:
                return self._dict[key]
    '''), encoding='utf-8')
    out = tmp_path / 'out.json'
    subprocess.run([sys.executable, '-m', 'lekalo14_analyzer.scan_py', str(tmp_path), str(out), 'shop'],
                   check=True, capture_output=True)
    found = [(one['kind'], one['name'])
             for row in json.loads(out.read_text(encoding='utf-8')) for one in row.get('groups', ())]
    assert ('registry', 'shop.store.Bag') not in found


def test_registry_class_makes_the_entry_itself(tmp_path):
    source = '''
        class Thing:
            def __init__(self, name):
                self.name = name

        class Maker:
            def __init__(self):
                self._items = {}

            def make(self, name):
                self._items[name] = Thing(name)
                return self._items[name]

            def get(self, name):
                return self._items[name]

        class Handed:
            def __init__(self):
                self._items = {}

            def add(self, name, thing: Thing):
                self._items[name] = thing

            def get(self, name):
                return self._items[name]
    '''
    assert registries(tmp_path, source) == [
        ('registry', 'shop.Handed', ['shop.Handed']),
    ]


def test_registry_entry_embedding_the_maker_is_no_registry(tmp_path):
    source = '''
        class Node:
            def __init__(self, name, parent):
                self.name = name
                self.parent = parent

        class Tree:
            def __init__(self):
                self._nodes: dict[str, Node] = {}

            def path(self, name):
                if name not in self._nodes:
                    self._nodes[name] = Node(name, self)
                return self._nodes[name]

            def find(self, name):
                return self._nodes[name]
    '''
    assert registries(tmp_path, source) == []


def test_registry_key_through_a_helper_of_any_name(tmp_path):
    source = '''
        class Thing:
            pass

        def key_of(name):
            return name.lower()

        class Store:
            def __init__(self):
                self._items = {}

            def put(self, name, thing: Thing):
                self._items[key_of(name)] = thing

            def get(self, name):
                return self._items[key_of(name)]
    '''
    assert registries(tmp_path, source) == [
        ('registry', 'shop.Store', ['shop.Store']),
    ]


def test_registry_key_mixing_two_parameters_is_no_key(tmp_path):
    source = '''
        class Thing:
            pass

        def key_of(*names):
            return ''.join(names)

        class Store:
            def __init__(self):
                self._items = {}

            def put(self, first, second, thing: Thing):
                self._items[key_of(first, second)] = thing

            def get(self, first, second):
                return self._items[key_of(first, second)]
    '''
    assert registries(tmp_path, source) == []


def test_registry_indexing_protocol_alone_is_a_container(tmp_path):
    source = '''
        class Item:
            pass

        class Inventory:
            def __init__(self, capacity: int):
                self._items: list[Item | None] = [None for _ in range(capacity)]

            def add(self, item: Item):
                for at, slot in enumerate(self._items):
                    if slot is None:
                        self._items[at] = item
                        return

            def __setitem__(self, index: int, value: Item):
                self._items[index] = value

            def __getitem__(self, index: int):
                return self._items[index]
    '''
    assert registries(tmp_path, source) == []


def test_registry_entry_from_a_handed_factory_is_an_object(tmp_path):
    source = '''
        class Thing:
            pass

        class Store:
            def __init__(self):
                self._items = {}

            def add(self, key, factory):
                self._items[key] = factory(key)

            def get(self, key):
                return self._items[key]
    '''
    assert registries(tmp_path, source) == [
        ('registry', 'shop.Store', ['shop.Store']),
    ]


def test_registry_value_class_reached_through_the_package_import(tmp_path):
    (tmp_path / 'pkg').mkdir(parents=True, exist_ok=True)
    (tmp_path / 'pkg' / '__init__.py').write_text('from .model import Item\n', encoding='utf-8')
    (tmp_path / 'pkg' / 'model.py').write_text('class Item:\n    pass\n', encoding='utf-8')
    (tmp_path / 'pkg' / 'store.py').write_text(textwrap.dedent('''
        from pkg import Item

        class Store:
            def __init__(self):
                self._items: dict[str, Item] = {}

            def put(self, key: str, item: Item) -> None:
                self._items[key] = item

            def get(self, key: str):
                return self._items[key]
    '''), encoding='utf-8')
    out = tmp_path / 'out.json'
    subprocess.run([sys.executable, '-m', 'lekalo14_analyzer.scan_py', str(tmp_path), str(out), 'pkg'],
                   check=True, capture_output=True)
    found = [(one['kind'], one['name'])
             for row in json.loads(out.read_text(encoding='utf-8')) for one in row.get('groups', ())]
    assert ('registry', 'pkg.store.Store') in found
