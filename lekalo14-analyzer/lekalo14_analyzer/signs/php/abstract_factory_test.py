"""Proves the abstract_factory sign on small PHP sources: what it finds and what it must not find."""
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


def found(tmp_path, files, kind='abstract_factory'):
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


FACTORY = '''<?php
namespace App;

interface ProductA {}
interface ProductB {}

interface Factory {
    public function createProductA(): ProductA;
    public function createProductB(): ProductB;
}

class ConcreteProductA implements ProductA {}
class ConcreteProductB implements ProductB {}
class ProductA2 implements ProductA {}
class ProductB2 implements ProductB {}

class FactoryOne implements Factory {
    public function createProductA(): ProductA { return new ConcreteProductA(); }
    public function createProductB(): ProductB { return new ConcreteProductB(); }
}
class FactoryTwo implements Factory {
    public function createProductA(): ProductA { return new ProductA2(); }
    public function createProductB(): ProductB { return new ProductB2(); }
}
'''


def test_two_factories_making_two_kinds_is_abstract_factory(tmp_path):
    """Two implementations, each making both kinds of object."""
    assert found(tmp_path, {'factory.php': FACTORY}) == [
        ('App.Factory', ['Factory', 'FactoryOne', 'FactoryTwo'], 18)]


def test_one_making_method_is_a_factory_method(tmp_path):
    """A single making method is not an abstract factory."""
    text = FACTORY.replace(
        "    public function createProductB(): ProductB;\n", "").replace(
        "    public function createProductB(): ProductB { return new ConcreteProductB(); }\n", "")
    assert found(tmp_path, {'factory.php': text}) == []


def test_methods_giving_plain_data_are_not_abstract_factory(tmp_path):
    """Methods giving strings or numbers make no kinds of object."""
    text = FACTORY.replace("public function createProductA(): ProductA;", "public function createProductA(): string;").replace(
        "public function createProductB(): ProductB;", "public function createProductB(): int;").replace(
        "return new ConcreteProductA();", "return 'a';").replace("return new ConcreteProductB();", "return 1;")
    assert found(tmp_path, {'factory.php': text}) == []


def test_one_implementation_is_not_abstract_factory(tmp_path):
    """Two implementations are needed."""
    text = FACTORY[:FACTORY.index('class FactoryTwo')]
    assert found(tmp_path, {'factory.php': text}) == []


def test_implementations_giving_the_same_class_are_not_abstract_factory(tmp_path):
    """Both methods must give different kinds."""
    text = FACTORY.replace("public function createProductB(): ProductB { return new ConcreteProductB(); }",
                           "public function createProductB(): ProductB { return new ConcreteProductA(); }")
    assert found(tmp_path, {'factory.php': text}) == []


def test_one_plain_method_in_the_contract_is_not_abstract_factory(tmp_path):
    """Every method of the contract must make an object, not just two of them."""
    text = FACTORY.replace(
        "    public function createProductB(): ProductB;\n",
        "    public function createProductB(): string;\n").replace(
        "    public function createProductB(): ProductB { return new ConcreteProductB(); }",
        "    public function createProductB(): string { return 'b'; }")
    assert found(tmp_path, {'factory.php': text}) == []


def test_factories_making_the_same_classes_are_not_abstract_factory(tmp_path):
    """Each implementation makes its own classes."""
    text = FACTORY.replace(
        "    public function createProductA(): ProductA { return new ProductA2(); }\n    public function createProductB(): ProductB { return new ProductB2(); }",
        "    public function createProductA(): ProductA { return new ConcreteProductA(); }\n    public function createProductB(): ProductB { return new ConcreteProductB(); }")
    assert found(tmp_path, {'factory.php': text}) == []


def test_two_methods_of_the_same_kind_are_not_abstract_factory(tmp_path):
    """Two or more different kinds of object: both methods give ProductA here."""
    text = '''<?php
namespace App;
interface ProductA {}
interface Factory {
    public function createProductA(): ProductA;
    public function createProductB(): ProductA;
}
class A1 implements ProductA {}
class A2 implements ProductA {}
class A3 implements ProductA {}
class A4 implements ProductA {}
class FactoryOne implements Factory {
    public function createProductA(): ProductA { return new A1(); }
    public function createProductB(): ProductA { return new A2(); }
}
class FactoryTwo implements Factory {
    public function createProductA(): ProductA { return new A3(); }
    public function createProductB(): ProductA { return new A4(); }
}
'''
    assert found(tmp_path, {'factory.php': text}) == []
