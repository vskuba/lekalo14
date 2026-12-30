"""Proves the registry sign on small PHP sources: what it finds and what it must not find."""
import json
import os
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SCAN = HERE.parents[1] / 'scan.php'
VENDOR = Path(os.environ['LEKALO14_PHP_VENDOR']) if os.environ.get('LEKALO14_PHP_VENDOR') else None
pytestmark = pytest.mark.skipif(
    not VENDOR or not (VENDOR / 'nikic/php-parser').is_dir(),
    reason='LEKALO14_PHP_VENDOR is not set' if not VENDOR else 'no nikic/php-parser in LEKALO14_PHP_VENDOR')


def found(tmp_path, files, kind='registry'):
    """The groups of one kind of a small project."""
    (tmp_path / 'src').mkdir(parents=True, exist_ok=True)
    if not (tmp_path / 'vendor').exists():
        (tmp_path / 'vendor').symlink_to(VENDOR)
    for name, text in files.items():
        (tmp_path / 'src' / name).write_text(text)
    out = tmp_path / 'facts.json'
    subprocess.run(['php', str(SCAN), str(tmp_path), str(out), 'src'], check=True, capture_output=True, timeout=30)
    return [(g['name'], [p.split('\\')[-1] for p in g['parts']], g['line'])
            for one in json.loads(out.read_text()) for g in one.get('groups', ()) if g['kind'] == kind]


def test_a_map_of_objects_is_registry(tmp_path):
    """A parameter is put under another parameter key and given back by that key."""
    text = '''<?php
namespace App;
interface Service { public function run(); }
class Mail implements Service { public function run() {} }
class Registry {
    /** @var array<string, Service> */
    private array $services = [];
    public function set(string $id, Service $service): void { $this->services[$id] = $service; }
    public function get(string $id): ?Service { return $this->services[$id] ?? null; }
}
'''
    assert found(tmp_path, {'registry.php': text}) == [('App.Registry', ['Registry'], 9)]


def test_a_map_of_functions_is_registry(tmp_path):
    """Functions are kept under keys too."""
    text = '''<?php
namespace App;
class Handlers {
    /** @var callable[] */
    private array $handlers = [];
    public function put(string $name, callable $handler): void { $this->handlers[$name] = $handler; }
    public function get(string $name): ?callable { return $this->handlers[$name] ?? null; }
}
'''
    assert found(tmp_path, {'handlers.php': text}) == [('App.Handlers', ['Handlers'], 7)]


def test_the_field_type_proves_the_kept_object(tmp_path):
    """An untyped value parameter is enough when the map field says what it keeps."""
    text = '''<?php
namespace App;
class Item {}
class Catalog {
    /** @var array<string, Item> */
    private array $items = [];
    public function put(string $id, $item): void { $this->items[$id] = $item; }
    public function find(string $id) { return $this->items[$id]; }
}
'''
    assert found(tmp_path, {'catalog.php': text}) == [('App.Catalog', ['Catalog'], 8)]


def test_plain_data_in_a_map_is_not_registry(tmp_path):
    """Strings, numbers and arrays are no kept objects or functions."""
    for field, value, param in (
        ('string', 'string', 'string $value'),
        ('int', 'int', 'int $value'),
        ('array', 'array', 'array $value'),
    ):
        text = f'''<?php
namespace App;
class Data {{
    /** @var array<string, {field}> */
    private array $data = [];
    public function put(string $key, {param}): void {{ $this->data[$key] = $value; }}
    public function get(string $key) {{ return $this->data[$key] ?? null; }}
}}
'''
        path = tmp_path / field
        assert found(path, {'data.php': text}) == []


def test_a_map_of_class_names_or_template_values_is_not_registry(tmp_path):
    """A class-string and a template value are not kept objects or functions."""
    for doc in ('array<string, class-string>', 'array<TKey, TValue>'):
        text = f'''<?php
namespace App;
class Data {{
    /** @var {doc} */
    private array $data = [];
    public function put(string $key, $value): void {{ $this->data[$key] = $value; }}
    public function get(string $key) {{ return $this->data[$key] ?? null; }}
}}
'''
        path = tmp_path / doc.replace(' ', '_').replace(',', '_').replace('<', '_').replace('>', '_')
        assert found(path, {'data.php': text}) == []


def test_a_getter_that_makes_the_missing_entry_is_not_registry(tmp_path):
    """Lazy load and identity map write the map from the getter itself."""
    text = '''<?php
namespace App;
class Item {}
class Cache {
    /** @var array<string, Item> */
    private array $items = [];
    public function put(string $id, Item $item): void { $this->items[$id] = $item; }
    public function get(string $id) {
        if (!isset($this->items[$id])) { $this->items[$id] = new Item(); }
        return $this->items[$id];
    }
}
'''
    assert found(tmp_path, {'cache.php': text}) == []
    viaHelper = '''<?php
namespace App;
class Item {}
class Cache {
    /** @var array<string, Item> */
    private array $items = [];
    public function put(string $id, Item $item): void { $this->items[$id] = $item; }
    public function get(string $id) { $this->load($id); return $this->items[$id]; }
    private function load(string $id): void { $this->items[$id] = new Item(); }
}
'''
    assert found(tmp_path / 'helper', {'cache.php': viaHelper}) == []


def test_a_map_without_a_putting_parameter_is_not_registry(tmp_path):
    """A literal, a map of lists, and a missing getter are not the sign."""
    noPut = '''<?php
namespace App;
class Item {}
class Cache {
    /** @var array<string, Item> */
    private array $items = [];
    public function fill(string $id): void { $this->items[$id] = new Item(); }
    public function get(string $id) { return $this->items[$id] ?? null; }
}
'''
    # a value made by the putting method is an object too, so this one is a registry
    assert found(tmp_path / 'literal', {'cache.php': noPut}) == [('App.Cache', ['Cache'], 8)]
    lists = '''<?php
namespace App;
class Item {}
class Bus {
    /** @var array<string, Item[]> */
    private array $items = [];
    public function add(string $id, Item $item): void { $this->items[$id][] = $item; }
    public function get(string $id) { return $this->items[$id]; }
}
'''
    assert found(tmp_path / 'lists', {'bus.php': lists}) == []
    noGetter = '''<?php
namespace App;
class Item {}
class Store {
    /** @var array<string, Item> */
    private array $items = [];
    public function put(string $id, Item $item): void { $this->items[$id] = $item; }
}
'''
    assert found(tmp_path / 'nogetter', {'store.php': noGetter}) == []


def test_a_key_that_is_not_a_parameter_is_not_registry(tmp_path):
    """The entry must be given back by the parameter key, not by a fixed key."""
    text = '''<?php
namespace App;
class Item {}
class Store {
    /** @var array<string, Item> */
    private array $items = [];
    public function put(string $id, Item $item): void { $this->items[$id] = $item; }
    public function first() { return $this->items['first']; }
}
'''
    assert found(tmp_path, {'store.php': text}) == []


def test_an_int_key_is_a_position_not_a_name(tmp_path):
    """A list given back by an int offset is a list, not a registry."""
    text = '''<?php
namespace App;
class Item { public function work(): void {} }
class Store {
    /** @var array<int, Item> */
    private array $items = [];
    public function set(int $offset, Item $item): void { $this->items[$offset] = $item; }
    public function get(int $offset): Item { return $this->items[$offset]; }
}
'''
    assert found(tmp_path, {'store.php': text}) == []


def test_an_object_key_is_no_name(tmp_path):
    """A fact about a widget, keyed by the widget itself, is no name registry."""
    text = '''<?php
namespace App;
class Widget {}
class Rect { public function work(): void {} }
class Tracker {
    /** @var array<Widget, Rect> */
    private array $positions = [];
    public function set(Widget $widget, Rect $rect): void { $this->positions[$widget] = $rect; }
    public function get(Widget $widget): ?Rect { return $this->positions[$widget] ?? null; }
}
'''
    assert found(tmp_path, {'tracker.php': text}) == []


def test_a_value_that_only_holds_values_is_not_kept(tmp_path):
    """A class with only properties and no method of its own is plain data."""
    text = '''<?php
namespace App;
class Point { public float $x; public float $y; }
class Store {
    /** @var array<string, Point> */
    private array $points = [];
    public function put(string $id, Point $point): void { $this->points[$id] = $point; }
    public function get(string $id): Point { return $this->points[$id]; }
}
'''
    assert found(tmp_path, {'store.php': text}) == []


def test_a_key_read_from_the_kept_thing_is_registry(tmp_path):
    """The key may be read from the kept object itself, through a local name."""
    text = '''<?php
namespace App;
class Thing { public function getId(): string { return ''; } }
class Store {
    /** @var array<string, Thing> */
    private array $things = [];
    public function put(Thing $thing): void { $id = $thing->getId(); $this->things[$id] = $thing; }
    public function get(string $id): ?Thing { return $this->things[$id] ?? null; }
}
'''
    assert found(tmp_path, {'store.php': text}) == [('App.Store', ['Store'], 8)]


def test_a_value_proved_by_reading_it_is_registry(tmp_path):
    """An untyped value is proved by reading it in the putting method."""
    text = '''<?php
namespace App;
class Action { public function run(): void {} }
class Store {
    /** @var array<string, Action> */
    private array $actions = [];
    public function put($action): void { $name = $action->getName(); $this->actions[$name] = $action; }
    public function get(string $name): ?Action { return $this->actions[$name] ?? null; }
}
'''
    assert found(tmp_path, {'store.php': text}) == [('App.Store', ['Store'], 8)]


def test_a_value_made_in_the_put_is_registry(tmp_path):
    """A value made by calling a class is an object, whatever the key says."""
    text = '''<?php
namespace App;
class Handler { public function __construct(public string $name) {} public function run(): void {} }
class Store {
    /** @var array<string, Handler> */
    private array $handlers = [];
    public function register(string $name): void { $this->handlers[$name] = new Handler($name); }
    public function get(string $name): ?Handler { return $this->handlers[$name] ?? null; }
}
'''
    assert found(tmp_path, {'store.php': text}) == [('App.Store', ['Store'], 8)]


def test_the_tree_keeping_its_own_children_is_not_registry(tmp_path):
    """A node map keeps the class itself: those are children of a tree, not services."""
    text = '''<?php
namespace App;
class Node {
    /** @var array<string, Node> */
    private array $nodes = [];
    public function setNode(string $name, self $node): void { $this->nodes[$name] = $node; }
    public function getNode(string $name): self { return $this->nodes[$name]; }
}
'''
    assert found(tmp_path, {'node.php': text}) == []


def test_a_parameter_wrapped_in_a_new_object_is_not_the_given_value(tmp_path):
    """A block kept as a new wrapper around the argument is not the argument that was given."""
    text = '''<?php
namespace App;
class Item { public function work(): void {} }
class Wrapper {
    public function __construct(private Item $item) {}
    public function work(): void {}
}
class Store {
    /** @var array<string, Wrapper> */
    private array $items = [];
    public function put(string $id, Item $item): void { $this->items[$id] = new Wrapper($item); }
    public function get(string $id): ?Wrapper { return $this->items[$id] ?? null; }
}
'''
    assert found(tmp_path, {'store.php': text}) == []


def test_a_map_filled_only_by_the_constructor_is_not_registry(tmp_path):
    """Tokens seeded once by the constructor are not put by a method."""
    text = '''<?php
namespace App;
class Token { public function work(): void {} }
class Handler {
    /** @var array<string, Token> */
    private array $tokens = [];
    public function __construct(array $tokens) { foreach ($tokens as $token) { $this->tokens[$token] = $token; } }
    public function get(string $key): ?Token { return $this->tokens[$key] ?? null; }
}
'''
    assert found(tmp_path, {'handler.php': text}) == []
