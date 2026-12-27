"""Tests for observer.py: a kept list of listeners, a method that adds one, a method that calls each."""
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
        from typing import Callable, Protocol

        class Observer(Protocol):
            def update(self, event): ...

        class Email(Observer):
            def update(self, event): ...

        class Log(Observer):
            def update(self, event): ...

        class Subject:
            def __init__(self):
                self.observers: list[Observer] = []

            def attach(self, observer: Observer):
                self.observers.append(observer)

            def notify(self, event):
                for observer in self.observers:
                    observer.update(event)

        class Dispatcher:
            def __init__(self):
                self.handlers: dict[str, list[Observer]] = {}

            def subscribe(self, name: str, handler: Observer):
                self.handlers.setdefault(name, []).append(handler)

            def fire(self, name: str, event):
                for key, handlers in self.handlers.items():
                    for handler in handlers:
                        handler.update(event)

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
    '''
    found = observers(tmp_path, source)
    assert ('observer', 'shop.Subject', ['shop.Email', 'shop.Log', 'shop.Subject']) in found
    assert ('observer', 'shop.Dispatcher', ['shop.Dispatcher', 'shop.Email', 'shop.Log']) in found
    assert ('observer', 'shop.Bus', ['shop.Bus']) in found
    assert ('observer', 'shop.TypedBus', ['shop.TypedBus']) in found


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
                    results.append(observer.update(self))
                return results

        class EarlyStop:
            def __init__(self):
                self.observers = []

            def attach(self, observer):
                self.observers.append(observer)

            def run(self):
                for observer in self.observers:
                    if observer.update(self):
                        return True
                return False

        class BreakStop:
            def __init__(self):
                self.observers = []

            def attach(self, observer):
                self.observers.append(observer)

            def run(self):
                for observer in self.observers:
                    observer.update(self)
                    break
    '''
    assert observers(tmp_path, source) == []


def test_observer_not_composite(tmp_path):
    source = '''
        class Node:
            def __init__(self):
                self.children: list[Node] = []

            def add(self, child: Node):
                self.children.append(child)

            def operation(self):
                for child in self.children:
                    child.operation()

        class Component:
            def operation(self): ...

        class Composite(Component):
            def __init__(self):
                self.children: list[Component] = []

            def add(self, child: Component):
                self.children.append(child)

            def operation(self):
                for child in self.children:
                    child.operation()

        class PlainNode:
            def __init__(self):
                self.children = []

            def add(self, child):
                self.children.append(child)

            def operation(self):
                for child in self.children:
                    child.operation()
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
                    word.upper()
    '''
    assert observers(tmp_path, plain) == []


def test_observer_not_a_list_filled_by_the_class_and_emptied_before_the_loop(tmp_path):
    source = '''
        class Item:
            def save(self):
                pass

            def save_deferred_fields(self):
                pass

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
                    item.save_deferred_fields()

        class RealSubject:
            def __init__(self):
                self.observers = []

            def attach(self, observer):
                self.observers.append(observer)

            def notify(self, event):
                for observer in self.observers:
                    observer.update(event)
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


def test_observer_forwarding_its_own_method_is_no_observer(tmp_path):
    source = '''
        class Box:
            def delete(self, layout):
                pass

        class Line:
            def __init__(self):
                self.boxes: list[Box] = []

            def add_box(self, box: Box):
                self.boxes.append(box)

            def delete(self, layout):
                for box in self.boxes:
                    box.delete(layout)
    '''
    assert observers(tmp_path, source) == []


def test_observer_a_bare_call_to_each_one_is_a_worker_not_a_notification(tmp_path):
    source = '''
        class Worker:
            def __init__(self):
                self.workers: list['Player'] = []

            def add(self, player: 'Player'):
                self.workers.append(player)

            def run(self):
                for player in self.workers:
                    player.work()

        class Player:
            def work(self):
                pass
    '''
    assert observers(tmp_path, source) == []


def test_observer_a_collection_of_its_own_elements_is_no_subject(tmp_path):
    source = '''
        class Sprite:
            def move(self, dx: float, dy: float):
                pass

        class SpriteList:
            def __init__(self):
                self.sprites: list[Sprite] = []

            def append(self, sprite: Sprite):
                self.sprites.append(sprite)

            def __len__(self):
                return len(self.sprites)

            def __iter__(self):
                return iter(self.sprites)

            def __getitem__(self, index: int):
                return self.sprites[index]

            def move_all(self, dx: float, dy: float):
                for sprite in self.sprites:
                    sprite.move(dx, dy)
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


def test_observer_element_told_news_computed_from_itself(tmp_path):
    source = '''
        from typing import Protocol

        class Widget(Protocol):
            def bbox(self): ...
            def move(self, x, y): ...

        class Align:
            def __init__(self):
                self.children = []

            def add(self, child):
                self.children.append(child)

            def align(self, top, bot):
                return (top + bot) / 2

            def update(self, child):
                top, bot = child.bbox()
                y = self.align(top, bot)
                for item in self.children:
                    x1, y1, x2, y2 = item.bbox()
                    item.move(0, y - self.align(y1, y2))

        class Inline:
            def __init__(self):
                self.children = []

            def add(self, child):
                self.children.append(child)

            def update(self):
                for item in self.children:
                    item.move(item.bbox()[0], 0)
    '''
    assert observers(tmp_path, source) == []
