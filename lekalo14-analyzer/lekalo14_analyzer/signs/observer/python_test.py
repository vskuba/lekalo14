"""Tests for observer.py: a kept list, set or map of callables, a public method puts a handed one in, another method calls each one itself."""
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


def observers(tmp_path, text):
    return [one for one in groups_of(tmp_path, text) if one[0] == 'observer']


def test_observer_list_map_and_callbacks(tmp_path):
    source = '''
        from typing import Callable

        class Bus:
            def __init__(self):
                self.callbacks = []

            def on(self, callback):
                self.callbacks.append(callback)

            def emit(self, event):
                for callback in self.callbacks:
                    callback(event)

        class TypedBus:
            def __init__(self):
                self.callbacks: list[Callable] = []

            def on(self, callback: Callable):
                self.callbacks.append(callback)

            def emit(self, event):
                for callback in self.callbacks:
                    callback(event)

        class Dispatcher:
            def __init__(self):
                self.handlers: dict[str, list[Callable]] = {}

            def subscribe(self, name: str, handler: Callable):
                self.handlers.setdefault(name, []).append(handler)

            def fire(self, name: str, event):
                for key, handlers in self.handlers.items():
                    for handler in handlers:
                        handler(event)

        class MapBus:
            def __init__(self):
                self.callbacks: dict[str, Callable] = {}

            def on(self, name: str, callback: Callable):
                self.callbacks[name] = callback

            def emit(self, event):
                for callback in self.callbacks.values():
                    callback(event)
    '''
    found = observers(tmp_path, source)
    assert ('observer', 'shop.Bus', ['shop.Bus']) in found
    assert ('observer', 'shop.TypedBus', ['shop.TypedBus']) in found
    assert ('observer', 'shop.Dispatcher', ['shop.Dispatcher']) in found
    assert ('observer', 'shop.MapBus', ['shop.MapBus']) in found


def test_observer_not_result_gathering_or_early_stop(tmp_path):
    source = '''
        class ResultGatherer:
            def __init__(self):
                self.observers = []

            def attach(self, observer):
                self.observers.append(observer)

            def run(self):
                results = []
                for observer in self.observers:
                    results.append(observer(self))
                return results

        class EarlyStop:
            def __init__(self):
                self.observers = []

            def attach(self, observer):
                self.observers.append(observer)

            def run(self):
                for observer in self.observers:
                    if observer(self):
                        return True
                return False

        class BreakStop:
            def __init__(self):
                self.observers = []

            def attach(self, observer):
                self.observers.append(observer)

            def run(self):
                for observer in self.observers:
                    observer(self)
                    break
    '''
    assert observers(tmp_path, source) == []


def test_observer_not_pipeline_or_plain_data(tmp_path):
    pipeline = '''
        def first(x):
            return x + 1

        def second(x):
            return x * 2

        def run(x):
            return second(first(x))
    '''
    assert observers(tmp_path, pipeline) == []
    plain = '''
        class Words:
            def __init__(self):
                self.words: list[str] = []

            def add(self, word: str):
                self.words.append(word)

            def run(self):
                for word in self.words:
                    word()
    '''
    assert observers(tmp_path, plain) == []


def test_observer_not_a_list_filled_by_the_class_and_emptied_before_the_loop(tmp_path):
    source = '''
        class Loader:
            def __init__(self):
                self.pending = []

            def fill(self, item):
                self.pending.append(item)

            def load(self, item):
                self.fill(item)

            def handle(self, items):
                self.pending = []
                for item in items:
                    self.load(item)
                for item in self.pending:
                    item()

        class RealSubject:
            def __init__(self):
                self.observers = []

            def attach(self, observer):
                self.observers.append(observer)

            def notify(self, event):
                for observer in self.observers:
                    observer(event)
    '''
    found = observers(tmp_path, source)
    assert ('observer', 'shop.RealSubject', ['shop.RealSubject']) in found
    assert all(one[1] != 'shop.Loader' for one in found)


def test_observer_loop_over_a_list_no_parameter_was_put_into(tmp_path):
    source = '''
        from typing import Callable

        class Node:
            def work(self):
                pass

        class Batch:
            def __init__(self):
                self._nodes: list[Node] = []
                self._drawn: list[Callable] = []

            def add(self, node: Node):
                self._nodes.append(node)
                self._drawn.append(node.work)

            def draw(self, value):
                for func in self._drawn:
                    func(value)
    '''
    assert observers(tmp_path, source) == []


def test_observer_callbacks_called_without_arguments(tmp_path):
    source = '''
        from typing import Callable

        class Response:
            def __init__(self):
                self._on_close: list[Callable[[], None]] = []

            def call_on_close(self, func: Callable[[], None]):
                self._on_close.append(func)

            def close(self):
                for func in self._on_close:
                    func()
    '''
    assert observers(tmp_path, source) == [
        ('observer', 'shop.Response', ['shop.Response']),
    ]


def test_observer_put_through_a_local_alias_of_a_map_entry(tmp_path):
    source = '''
        from typing import Callable

        class InputManager:
            def __init__(self):
                self._subscribers: dict[str, set[Callable[[str], None]]] = {}

            def subscribe(self, name: str, subscriber):
                old = self._subscribers.get(name, set())
                old.add(subscriber)
                self._subscribers[name] = old

            def fire(self, name: str, state: str):
                if name in self._subscribers:
                    for subscriber in tuple(self._subscribers[name]):
                        subscriber(state)
    '''
    assert observers(tmp_path, source) == [
        ('observer', 'shop.InputManager', ['shop.InputManager']),
    ]


def test_observer_put_through_a_helper_of_the_module(tmp_path):
    source = '''
        from typing import Callable

        class Manager:
            def __init__(self):
                self.listeners: list[Callable[[str], None]] = []

            def register(self, handler: Callable[[str], None]):
                grow_sequence(self.listeners, handler, append_if=callable)

            def dispatch(self, event: str):
                for listener in self.listeners:
                    listener(event)

        def grow_sequence(destination, source, append_if):
            if append_if(source):
                destination.append(source)
            else:
                destination.extend(source)
    '''
    assert observers(tmp_path, source) == [
        ('observer', 'shop.Manager', ['shop.Manager']),
    ]


def test_observer_requires_a_public_putter(tmp_path):
    source = '''
        class Hidden:
            def __init__(self):
                self.callbacks = []

            def _attach(self, callback):
                self.callbacks.append(callback)

            def emit(self, event):
                for callback in self.callbacks:
                    callback(event)
    '''
    assert observers(tmp_path, source) == []


def test_observer_through_try_and_a_copy_of_the_list(tmp_path):
    source = '''
        class Safe:
            def __init__(self):
                self.callbacks = []

            def on(self, callback):
                self.callbacks.append(callback)

            def emit(self, event):
                for callback in self.callbacks.copy():
                    try:
                        callback(event)
                    except Exception:
                        pass
    '''
    assert observers(tmp_path, source) == [
        ('observer', 'shop.Safe', ['shop.Safe']),
    ]


def test_observer_tuple_unpacked_beside_its_arguments(tmp_path):
    source = '''
        class Deferred:
            def __init__(self):
                self.callbacks = []

            def call_after(self, callback, value):
                self.callbacks.append((callback, value))

            def run(self):
                for callback, value in self.callbacks:
                    callback(value)
    '''
    assert observers(tmp_path, source) == [
        ('observer', 'shop.Deferred', ['shop.Deferred']),
    ]
