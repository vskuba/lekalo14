"""Proves the template method sign on small PHP sources: what it finds and what it must not find."""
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


def found(tmp_path, files, kind='template_method'):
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


def test_getters_over_fields_are_not_a_template_method(tmp_path):
    """A computed property over getters only reads a field or puts values together: no work in the children."""
    text = '''<?php
namespace App;
abstract class Shape {
    public function isFirstClassCallable(): bool {
        $args = $this->getArgs();
        return count($args) === 1 && $args[0] instanceof Marker;
    }
    abstract protected function getArgs(): array;
}
class First extends Shape { protected function getArgs(): array { return $this->args; } }
class Second extends Shape { protected function getArgs(): array { return [$this->first, $this->second]; } }
'''
    assert found(tmp_path, {'shape.php': text}) == []


def test_one_step_reads_while_another_step_works_in_two_children(tmp_path):
    """A template method needs at least one step with real work in two or more children."""
    text = '''<?php
namespace App;
abstract class Task {
    public function run(): void {
        $this->name();
        $this->step();
    }
    abstract protected function name(): string;
    abstract protected function step(): void;
}
class First extends Task {
    protected function name(): string { return $this->name; }
    protected function step(): void { echo 'first'; }
}
class Second extends Task {
    protected function name(): string { return $this->name; }
    protected function step(): void { echo 'second'; }
}
'''
    assert found(tmp_path, {'task.php': text}) == [('App.Task::run', ['First', 'Second', 'Task'], 5)]


def test_a_parent_calls_its_abstract_step_in_two_children(tmp_path):
    """The first call to an abstract step is the line; the parent and its children are the parts."""
    text = '''<?php
namespace App;
abstract class Task {
    public function run(): void {
        $this->start();
        $this->step();
        $this->finish();
    }
    protected function start(): void {}
    abstract protected function step(): void;
    protected function finish(): void {}
}
class First extends Task { protected function step(): void { echo 'first'; } }
class Second extends Task { protected function step(): void { echo 'second'; } }
'''
    assert found(tmp_path, {'task.php': text}) == [
        ('App.Task::run', ['First', 'Second', 'Task'], 6)]


def test_the_step_may_be_implemented_by_an_ancestor(tmp_path):
    """Two concrete children can inherit one implementation from a class between them and the parent."""
    text = '''<?php
namespace App;
abstract class Task {
    public function run(): void { $this->step(); }
    abstract protected function step(): void;
}
abstract class BaseTask extends Task {
    protected function step(): void { echo 'base'; }
}
class First extends BaseTask {}
class Second extends BaseTask {}
'''
    assert found(tmp_path, {'task.php': text}) == [
        ('App.Task::run', ['First', 'Second', 'Task'], 4)]


def test_one_working_child_is_not_a_template_method(tmp_path):
    """One child doing work and another only reading a field is not enough."""
    text = '''<?php
namespace App;
abstract class Task {
    public function run(): void { $this->value(); }
    abstract protected function value(): string;
}
class First extends Task { protected function value(): string { return $this->name; } }
class Second extends Task { protected function value(): string { return strtoupper($this->name); } }
'''
    assert found(tmp_path, {'task.php': text}) == []


def test_a_step_that_only_creates_is_factory_method(tmp_path):
    """When every child only gives back a new object, the sign belongs to factory method."""
    text = '''<?php
namespace App;
class Product {}
abstract class Factory {
    public function make(): Product { $product = $this->create(); echo 'made'; return $product; }
    abstract protected function create(): Product;
}
class First extends Factory { protected function create(): Product { return new Product(); } }
class Second extends Factory { protected function create(): Product { return new Product(); } }
'''
    assert found(tmp_path, {'factory.php': text}) == []


def test_a_step_that_creates_through_a_static_factory_or_after_validation_is_factory_method(tmp_path):
    """A step that only gives back a new object is factory method, however the body is written."""
    static = '''<?php
namespace App;
class Product {}
abstract class Factory {
    public function make(): Product { $product = $this->create(); echo 'made'; return $product; }
    abstract protected function create(): Product;
}
class First extends Factory { protected function create(): Product { return Product::make(); } }
class Second extends Factory { protected function create(): Product { return Product::make(); } }
'''
    assert found(tmp_path / 'static', {'factory.php': static}) == []
    checked = '''<?php
namespace App;
class Product {}
abstract class Factory {
    public function make(): Product { $product = $this->create(); echo 'made'; return $product; }
    abstract protected function create(): Product;
}
class First extends Factory { protected function create(): Product { return new Product(); } }
class Second extends Factory {
    protected function create(): Product {
        if (!class_exists(Product::class)) { throw new \\RuntimeException('missing'); }
        return new Product();
    }
}
'''
    assert found(tmp_path / 'checked', {'factory.php': checked}) == []
    helper = '''<?php
namespace App;
class Product {}
abstract class Factory {
    public function make(): Product { $product = $this->create(); echo 'made'; return $product; }
    abstract protected function create(): Product;
}
class First extends Factory {
    protected function create(): Product { $product = $this->instantiate(); return $product; }
    protected function instantiate(): Product { return new Product(); }
}
class Second extends Factory { protected function create(): Product { return new Product(); } }
'''
    assert found(tmp_path / 'helper', {'factory.php': helper}) == []
    closed = '''<?php
namespace App;
class Product {}
abstract class Factory {
    public function make(): Product { $product = $this->create(); echo 'made'; return $product; }
    abstract protected function create(): Product;
}
class First extends Factory { protected function create(): Product { return new Product(); } }
class Second extends Factory {
    protected function create(): Product {
        $check = function (): int { return 1; };
        return new Product();
    }
}
'''
    assert found(tmp_path / 'closed', {'factory.php': closed}) == []


def test_a_step_that_only_gives_a_constant_is_not_template_method(tmp_path):
    """A getter of a literal or a class constant is not a step with work in the children."""
    for first, second in (("return 'one';", "return 'two';"), ("return self::NAME;", "return self::NAME;")):
        text = f'''<?php
namespace App;
abstract class Named {{
    public function run(): string {{ return $this->name(); }}
    abstract protected function name(): string;
}}
class First extends Named {{ protected function name(): string {{ {first} }} }}
class Second extends Named {{ protected function name(): string {{ {second} }} }}
'''
        path = tmp_path / str(abs(hash(first + second)))
        assert found(path, {'named.php': text}) == []


def test_one_child_or_a_concrete_step_is_not_template_method(tmp_path):
    """The step must be abstract in the parent and have two children implementing it."""
    one = '''<?php
namespace App;
abstract class Task {
    public function run(): void { $this->step(); }
    abstract protected function step(): void;
}
class Only extends Task { protected function step(): void { echo 'only'; } }
'''
    assert found(tmp_path / 'one', {'task.php': one}) == []
    concrete = '''<?php
namespace App;
abstract class Task {
    public function run(): void { $this->step(); }
    protected function step(): void { echo 'parent'; }
}
class First extends Task {}
class Second extends Task {}
'''
    assert found(tmp_path / 'concrete', {'task.php': concrete}) == []
    uncalled = '''<?php
namespace App;
abstract class Task {
    public function run(): void { echo 'run'; }
    abstract protected function step(): void;
}
class First extends Task { protected function step(): void { echo 'first'; } }
class Second extends Task { protected function step(): void { echo 'second'; } }
'''
    assert found(tmp_path / 'uncalled', {'task.php': uncalled}) == []


def test_one_find_per_parent_for_the_method_calling_the_most_steps(tmp_path):
    """A parent with two calling methods gives one find, for the method calling the most steps."""
    text = '''<?php
namespace App;
abstract class Task {
    public function small(): void { $this->stepOne(); }
    public function big(): void { $this->stepOne(); $this->stepTwo(); }
    abstract protected function stepOne(): void;
    abstract protected function stepTwo(): void;
}
class First extends Task {
    protected function stepOne(): void { echo 'one'; }
    protected function stepTwo(): void { echo 'two'; }
}
class Second extends Task {
    protected function stepOne(): void { echo 'one'; }
    protected function stepTwo(): void { echo 'two'; }
}
'''
    assert found(tmp_path, {'task.php': text}) == [('App.Task::big', ['First', 'Second', 'Task'], 5)]
