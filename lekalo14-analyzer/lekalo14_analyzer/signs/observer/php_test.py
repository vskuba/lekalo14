"""Proves the observer sign on small PHP sources: what it finds and what it must not find."""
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


def found(tmp_path, files, kind='observer'):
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


NOTICE = '''<?php
namespace App;

interface Listener { public function notify($event); }

class First implements Listener { public function notify($event) {} }
class Second implements Listener { public function notify($event) {} }

class Publisher {
    /** @var Listener[] */
    private array $listeners = [];
    public function add(Listener $listener): void { {put} }
    public function send($event): void { {loop} }
}
'''


@pytest.mark.parametrize('put, loop', [
    ('$this->listeners[] = $listener;', 'foreach ($this->listeners as $one) { $one->notify($event); }'),
    ('array_push($this->listeners, $listener);', 'foreach ($this->listeners as $one) { $one->notify($event); }'),
    ('$this->listeners[] = $listener;', '$all = $this->listeners; foreach ($all as $one) { $one->notify($event); }'),
])
def test_a_list_of_listeners_is_observer(tmp_path, put, loop):
    """A list filled by a parameter and walked with a call whose answer is ignored."""
    assert found(tmp_path, {'pub.php': NOTICE.replace('{put}', put).replace('{loop}', loop)}) == [
        ('App.Publisher', ['First', 'Publisher', 'Second'], 13)]


def test_a_map_of_lists_is_observer(tmp_path):
    """Each event has its own list; the loop takes one list by key."""
    text = '''<?php
namespace App;
interface Listener { public function notify($event); }
class First implements Listener { public function notify($event) {} }
class Second implements Listener { public function notify($event) {} }
class Publisher {
    /** @var array<string, Listener[]> */
    private array $listeners = [];
    public function add(string $event, Listener $listener): void { $this->listeners[$event][] = $listener; }
    public function send(string $event): void { foreach ($this->listeners[$event] as $one) { $one->notify($event); } }
}
'''
    assert found(tmp_path, {'pub.php': text}) == [
        ('App.Publisher', ['First', 'Publisher', 'Second'], 10)]


def test_functions_given_to_a_list_are_observer(tmp_path):
    """A list of callables called as statements."""
    text = '''<?php
namespace App;
class Bus {
    /** @var callable[] */
    private array $handlers = [];
    public function on(callable $handler): void { $this->handlers[] = $handler; }
    public function emit($event): void { foreach ($this->handlers as $handler) { $handler($event); } }
}
'''
    assert found(tmp_path, {'bus.php': text}) == [('App.Bus', ['Bus'], 7)]


def test_a_storage_of_objects_is_a_list(tmp_path):
    """A field of SplObjectStorage filled by attach and walked by foreach."""
    text = '''<?php
namespace App;
class Bus {
    private \\SplObjectStorage $handlers;
    public function __construct() { $this->handlers = new \\SplObjectStorage(); }
    public function on($handler): void { $this->handlers->attach($handler); }
    public function emit($event): void { foreach ($this->handlers as $handler) { $handler->handle($event); } }
}
'''
    assert found(tmp_path, {'bus.php': text}) == [('App.Bus', ['Bus'], 7)]


def test_a_loop_that_gathers_or_stops_is_not_observer(tmp_path):
    """Answers used, gathered or returning at the first answer are strategy, chain or pipeline, not observer."""
    for loop in (
        'foreach ($this->listeners as $one) { $answers[] = $one->notify($event); }',
        'foreach ($this->listeners as $one) { $answer = $one->notify($event); }',
        'foreach ($this->listeners as $one) { if ($one->notify($event)) { return; } }',
        'foreach ($this->listeners as $one) { return $one->notify($event); }',
        'foreach ($this->listeners as $one) { $event = $one->change($event); }',
        'foreach ($this->listeners as $one) { $one->notify($event); break; }',
    ):
        path = tmp_path / str(abs(hash(loop)))
        assert found(path, {'pub.php': NOTICE.replace('{put}', '$this->listeners[] = $listener;').replace('{loop}', loop)}) == []


def test_a_loop_over_something_else_is_not_observer(tmp_path):
    """No putting method, a foreign list, or a list of plain data."""
    assert found(tmp_path, {'pub.php': NOTICE.replace('{put}', '').replace('{loop}',
        'foreach ($this->listeners as $one) { $one->notify($event); }')}) == []
    assert found(tmp_path, {'pub.php': NOTICE.replace('{put}', '$this->listeners[] = $listener;').replace('{loop}',
        'foreach ($other as $one) { $one->notify($event); }')}) == []
    plain = '''<?php
namespace App;
class Names {
    /** @var string[] */
    private array $names = [];
    public function add(string $name): void { $this->names[] = $name; }
    public function run(): void { foreach ($this->names as $one) { strlen($one); } }
}
'''
    assert found(tmp_path, {'names.php': plain}) == []


def test_a_composite_is_not_observer(tmp_path):
    """A class of the same interface walks its own kind and calls the method of the same name."""
    text = '''<?php
namespace App;
interface Node { public function run($x); }
class Leaf implements Node { public function run($x) {} }
class Group implements Node {
    /** @var Node[] */
    private array $children = [];
    public function add(Node $child): void { $this->children[] = $child; }
    public function run($x): void { foreach ($this->children as $one) { $one->run($x); } }
}
'''
    assert found(tmp_path, {'tree.php': text}) == []


def test_a_composite_forwarding_a_caller_chosen_method_is_not_observer(tmp_path):
    """A dynamic method name forwarded to every part is a composite, not a fixed notification."""
    text = '''<?php
namespace App;
class Item { public function run(): void {} }
class Composite {
    /** @var Item[] */
    private array $items = [];
    public function add(Item $item): void { $this->items[] = $item; }
    public function __call($method, array $args): self {
        foreach ($this->items as $item) { $item->{$method}(...$args); }
        return $this;
    }
}
'''
    assert found(tmp_path, {'composite.php': text}) == []


def test_own_parts_that_hold_the_owner_are_not_observers(tmp_path):
    """A table refreshing its own columns walks its parts, not subscribers."""
    text = '''<?php
namespace App;
class Table {
    /** @var Column[] */
    private array $columns = [];
    public function addColumn(Column $column): void { $this->columns[] = $column; }
    public function refresh(): void { foreach ($this->columns as $column) { $column->update(); } }
}
class Column {
    public function __construct(private Table $table) {}
    public function update(): void {}
}
'''
    assert found(tmp_path, {'table.php': text}) == []


def test_a_closure_that_keeps_the_callback_is_not_a_call(tmp_path):
    """A loop that builds closures is not calling the kept ones."""
    text = '''<?php
namespace App;
class Deferred {
    /** @var callable[] */
    private array $jobs = [];
    public function add(callable $job): void { $this->jobs[] = $job; }
    public function run(): void {
        foreach ($this->jobs as $job) {
            $this->wrapped[] = function () use ($job) { $job(); };
        }
    }
}
'''
    assert found(tmp_path, {'jobs.php': text}) == []


def test_kept_objects_that_are_read_are_not_observers(tmp_path):
    """A collector that reads its kept clients is not a subject notifying them."""
    text = '''<?php
namespace App;
class Client { public function getCalls(): array { return []; } public function clearCalls(): void {} }
class Collector {
    /** @var Client[] */
    private array $clients = [];
    public function add(Client $client): void { $this->clients[] = $client; }
    public function reset(): void { foreach ($this->clients as $client) { $client->clearCalls(); } }
    public function collect(): void {
        foreach ($this->clients as $client) { $this->data[] = $client->getCalls(); }
    }
}
'''
    assert found(tmp_path, {'collector.php': text}) == []


def test_subscribers_given_only_by_the_constructor_are_not_observers(tmp_path):
    """Extensions that only the constructor puts in are not added by a method."""
    text = '''<?php
namespace App;
interface Extension { public function build($builder); }
class Wrapper {
    /** @var Extension[] */
    private array $extensions = [];
    public function __construct(array $extensions) { foreach ($extensions as $extension) { $this->extensions[] = $extension; } }
    public function build($builder): void { foreach ($this->extensions as $extension) { $extension->build($builder); } }
}
'''
    assert found(tmp_path, {'wrapper.php': text}) == []


def test_a_stack_the_class_empties_itself_is_its_own_work(tmp_path):
    """A list filled by the class and taken out by array_shift is a stack, not a subscription."""
    text = '''<?php
namespace App;
class Item {
    public function update(): void {}
}
class Stack {
    /** @var Item[] */
    private array $loops = [];
    public function enter(Item $node): void { $this->loops[] = $node; }
    public function leave(): void { array_shift($this->loops); }
    public function mark(): void { foreach ($this->loops as $loop) { $loop->update(); } }
}
'''
    assert found(tmp_path, {'stack.php': text}) == []


def test_an_object_built_and_handed_on_is_not_a_notice(tmp_path):
    """Closures that fill a new object made in the method build, they are not notified."""
    text = '''<?php
namespace App;
class Builder {
    /** @var callable[] */
    private array $handlers = [];
    public function add(callable $handler): void { $this->handlers[] = $handler; }
    public function resolve($value) {
        $resolver = new self();
        foreach ($this->handlers as $handler) { $handler($resolver); }
        return $resolver->resolve($value);
    }
}
'''
    assert found(tmp_path, {'builder.php': text}) == []
