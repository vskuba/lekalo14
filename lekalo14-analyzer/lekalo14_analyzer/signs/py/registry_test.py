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
