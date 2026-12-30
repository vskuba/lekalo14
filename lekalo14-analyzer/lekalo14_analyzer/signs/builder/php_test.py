"""Proves the builder sign on small PHP sources: what it finds and what it must not find."""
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


def found(tmp_path, files, kind='builder'):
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


def test_three_fluent_methods_and_a_making_method(tmp_path):
    """The making method gives back a new object built from two of the fluent fields."""
    text = '''<?php
namespace App;
class Product { public function __construct($a, $b, $c) {} }
class Builder {
    private $a;
    private $b;
    private $c;
    public function withA($a): self { $this->a = $a; return $this; }
    public function withB($b): self { $this->b = $b; return $this; }
    public function withC($c): self { $this->c = $c; return $this; }
    public function build(): Product { return new Product($this->a, $this->b, $this->c); }
}
'''
    assert found(tmp_path, {'builder.php': text}) == [('App.Builder', ['Builder'], 11)]


def test_a_filled_list_and_a_made_variable_are_builder(tmp_path):
    """A fluent method may fill a list; the making method may fill the new object through a variable."""
    text = '''<?php
namespace App;
class Product { public $a; public $b; }
class Builder {
    private array $parts = [];
    private $a;
    private $b;
    public function add($part): self { $this->parts[] = $part; return $this; }
    public function withA($a): self { $this->a = $a; return $this; }
    public function withB($b): self { $this->b = $b; return $this; }
    public function build(): Product {
        $product = new Product();
        $product->a = $this->a;
        $product->b = $this->b;
        return $product;
    }
}
'''
    assert found(tmp_path, {'builder.php': text}) == [('App.Builder', ['Builder'], 12)]


def test_fields_through_local_variables_and_a_library_object(tmp_path):
    """The fields may come through local variables and the made object may be of a library class."""
    text = '''<?php
namespace App;
class Builder {
    private $a;
    private $b;
    private $c;
    public function withA($a): self { $this->a = $a; return $this; }
    public function withB($b): self { $this->b = $b; return $this; }
    public function withC($c): self { $this->c = $c; return $this; }
    public function build(): \\ArrayObject {
        $first = $this->a;
        $second = $this->b;
        return new \\ArrayObject([$first, $second]);
    }
}
'''
    assert found(tmp_path, {'builder.php': text}) == [('App.Builder', ['Builder'], 13)]


def test_a_private_making_method_is_not_builder(tmp_path):
    """The building method is public and gives the made object to the caller."""
    text = '''<?php
namespace App;
class Product { public function __construct($a, $b, $c) {} }
class Builder {
    private $a;
    private $b;
    private $c;
    public function withA($a): self { $this->a = $a; return $this; }
    public function withB($b): self { $this->b = $b; return $this; }
    public function withC($c): self { $this->c = $c; return $this; }
    private function build(): Product { return new Product($this->a, $this->b, $this->c); }
}
'''
    assert found(tmp_path, {'builder.php': text}) == []


def test_a_class_whose_public_methods_mostly_do_other_work_is_not_builder(tmp_path):
    """A service with a few fluent setters and many other public methods is no builder."""
    text = '''<?php
namespace App;
class Product { public function __construct($a, $b, $c) {} }
class Service {
    private $a;
    private $b;
    private $c;
    public function withA($a): self { $this->a = $a; return $this; }
    public function withB($b): self { $this->b = $b; return $this; }
    public function withC($c): self { $this->c = $c; return $this; }
    public function build(): Product { return new Product($this->a, $this->b, $this->c); }
    public function runOne(): void {}
    public function runTwo(): void {}
    public function runThree(): void {}
}
'''
    assert found(tmp_path, {'service.php': text}) == []


def test_a_product_named_iterator_that_is_not_an_iterator_is_builder(tmp_path):
    """A class name is no proof of being an iterator; its declaration is."""
    text = '''<?php
namespace App;
class ProductIterator { public function __construct($a, $b) {} public function work(): void {} }
class Builder {
    private $a;
    private $b;
    private $c;
    public function withA($a): self { $this->a = $a; return $this; }
    public function withB($b): self { $this->b = $b; return $this; }
    public function withC($c): self { $this->c = $c; return $this; }
    public function build(): ProductIterator { return new ProductIterator($this->a, $this->b); }
}
'''
    assert found(tmp_path, {'builder.php': text}) == [('App.Builder', ['Builder'], 11)]


def test_a_making_method_named_get_iterator_is_builder(tmp_path):
    """The method name is no proof: a public method that builds a non-iterator is a builder."""
    text = '''<?php
namespace App;
class Product { public function __construct($a, $b) {} }
class Builder {
    private $a; private $b; private $c;
    public function withA($a): self { $this->a = $a; return $this; }
    public function withB($b): self { $this->b = $b; return $this; }
    public function withC($c): self { $this->c = $c; return $this; }
    public function getIterator(): Product { return new Product($this->a, $this->b); }
}
'''
    assert found(tmp_path, {'builder.php': text}) == [('App.Builder', ['Builder'], 9)]


def test_a_custom_iterator_implementing_iterator_is_not_builder(tmp_path):
    """A made class that declares the standard Iterator interface is no product of a builder."""
    text = '''<?php
namespace App;
class ProductIterator implements \\Iterator {}
class Builder {
    private $a; private $b; private $c;
    public function withA($a): self { $this->a = $a; return $this; }
    public function withB($b): self { $this->b = $b; return $this; }
    public function withC($c): self { $this->c = $c; return $this; }
    public function build(): ProductIterator { return new ProductIterator($this->a, $this->b); }
}
'''
    assert found(tmp_path, {'builder.php': text}) == []


def test_a_fluent_entity_without_a_making_method_is_not_builder(tmp_path):
    """A fluent setter on an entity has no method that makes another object."""
    text = '''<?php
namespace App;
class Entity {
    private $a;
    private $b;
    private $c;
    public function withA($a): self { $this->a = $a; return $this; }
    public function withB($b): self { $this->b = $b; return $this; }
    public function withC($c): self { $this->c = $c; return $this; }
}
'''
    assert found(tmp_path, {'entity.php': text}) == []


def test_a_query_that_only_gives_back_text_is_not_builder(tmp_path):
    """A method that returns text is no making method."""
    text = '''<?php
namespace App;
class Query {
    private $a;
    private $b;
    private $c;
    public function setA($a): self { $this->a = $a; return $this; }
    public function setB($b): self { $this->b = $b; return $this; }
    public function setC($c): self { $this->c = $c; return $this; }
    public function sql(): string { return $this->a.' '.$this->b.' '.$this->c; }
}
'''
    assert found(tmp_path, {'query.php': text}) == []


def test_fewer_than_three_fluent_methods_is_not_builder(tmp_path):
    """Three fluent methods are required."""
    text = '''<?php
namespace App;
class Product {}
class Builder {
    private $a;
    private $b;
    public function withA($a): self { $this->a = $a; return $this; }
    public function withB($b): self { $this->b = $b; return $this; }
    public function build(): Product { return new Product($this->a, $this->b); }
}
'''
    assert found(tmp_path, {'builder.php': text}) == []


def test_fewer_than_two_fluent_fields_used_is_not_builder(tmp_path):
    """The made object must use two of the fields set by the fluent methods."""
    text = '''<?php
namespace App;
class Product { public function __construct($a) {} }
class Builder {
    private $a;
    private $b;
    private $c;
    public function withA($a): self { $this->a = $a; return $this; }
    public function withB($b): self { $this->b = $b; return $this; }
    public function withC($c): self { $this->c = $c; return $this; }
    public function build(): Product { return new Product($this->a); }
}
'''
    assert found(tmp_path, {'builder.php': text}) == []


def test_fields_only_logged_are_not_builder(tmp_path):
    """Two fields named in the making method do not count when the new object is made from none of them."""
    text = '''<?php
namespace App;
class Product {}
class Builder {
    private $a;
    private $b;
    private $c;
    public function withA($a): self { $this->a = $a; return $this; }
    public function withB($b): self { $this->b = $b; return $this; }
    public function withC($c): self { $this->c = $c; return $this; }
    public function build(): Product {
        $this->log($this->a, $this->b);
        return new Product();
    }
    private function log($a, $b): void {}
}
'''
    assert found(tmp_path, {'builder.php': text}) == []


def test_returning_an_existing_field_is_not_builder(tmp_path):
    """A method that gives back a kept object, not a newly made one, is no builder."""
    text = '''<?php
namespace App;
class Product {}
class Builder {
    private $a;
    private $b;
    private $c;
    private Product $product;
    public function withA($a): self { $this->a = $a; return $this; }
    public function withB($b): self { $this->b = $b; return $this; }
    public function withC($c): self { $this->c = $c; return $this; }
    public function build(): Product { return $this->product; }
}
'''
    assert found(tmp_path, {'builder.php': text}) == []


def test_an_unchangeable_builder_is_builder(tmp_path):
    """Methods that give back a new copy of the builder carry the value; build makes the product."""
    text = '''<?php
namespace App;
class Product { public function __construct(public $a, public $b, public $c) {} }
class Builder {
    private $a; private $b; private $c;
    public function withA($a): self { return new self($a, $this->b, $this->c); }
    public function withB($b): self { return new self($this->a, $b, $this->c); }
    public function withC($c): self { return new self($this->a, $this->b, $c); }
    public function __construct($a = null, $b = null, $c = null) { $this->a = $a; $this->b = $b; $this->c = $c; }
    public function build(): Product { return new Product($this->a, $this->b, $this->c); }
}
'''
    assert found(tmp_path, {'builder.php': text}) == [('App.Builder', ['Builder'], 10)]


def test_a_clone_builder_is_builder(tmp_path):
    """Methods that set fields on a clone and give the clone back are fluent."""
    text = '''<?php
namespace App;
class Product { public function __construct(public $a, public $b, public $c) {} }
class Builder {
    private $a; private $b; private $c;
    public function withA($a): self { $copy = clone $this; $copy->a = $a; return $copy; }
    public function withB($b): self { $copy = clone $this; $copy->b = $b; return $copy; }
    public function withC($c): self { $copy = clone $this; $copy->c = $c; return $copy; }
    public function build(): Product { return new Product($this->a, $this->b, $this->c); }
}
'''
    assert found(tmp_path, {'builder.php': text}) == [('App.Builder', ['Builder'], 9)]


def test_an_iterator_made_in_get_iterator_is_not_builder(tmp_path):
    """Giving the fields out as an iterator builds nothing."""
    text = '''<?php
namespace App;
class Rule {
    private $a; private $b; private $c;
    public function withA($a): self { $this->a = $a; return $this; }
    public function withB($b): self { $this->b = $b; return $this; }
    public function withC($c): self { $this->c = $c; return $this; }
    public function getIterator(): Traversable { return new ArrayIterator([$this->a, $this->b, $this->c]); }
}
'''
    assert found(tmp_path, {'rule.php': text}) == []
