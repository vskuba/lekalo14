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


SPLIT = '''<?php
namespace App;
interface Reader {}
interface Writer {}
interface ReaderFactory {
    public function createReader(): Reader;
}
interface WriterFactory {
    public function createWriter(): Writer;
}
class CsvReader implements Reader {}
class CsvWriter implements Writer {}
class XmlReader implements Reader {}
class XmlWriter implements Writer {}
class CsvFactory implements ReaderFactory, WriterFactory {
    public function createReader(): Reader { return new CsvReader(); }
    public function createWriter(): Writer { return new CsvWriter(); }
}
class XmlFactory implements ReaderFactory, WriterFactory {
    public function createReader(): Reader { return new XmlReader(); }
    public function createWriter(): Writer { $made = new XmlWriter(); return $made; }
}
'''


def test_split_contract_over_two_interfaces_is_abstract_factory(tmp_path):
    """Two one-method interfaces, the same two factories answering for both."""
    assert found(tmp_path, {'split.php': SPLIT}) == [
        ('App.ReaderFactory', ['ReaderFactory', 'CsvFactory', 'XmlFactory'], 16)]


def test_split_with_only_one_shared_interface_is_not_abstract_factory(tmp_path):
    """Both factories answer for the reader only; the writer is shared by none."""
    text = SPLIT.replace("class XmlFactory implements ReaderFactory, WriterFactory {",
                         "class XmlFactory implements ReaderFactory {")
    text = text.replace(
        "    public function createWriter(): Writer { $made = new XmlWriter(); return $made; }\n", "")
    text = text.replace("class CsvFactory implements ReaderFactory, WriterFactory {",
                        "class CsvFactory implements ReaderFactory {")
    text = text.replace(
        "    public function createWriter(): Writer { return new CsvWriter(); }\n", "")
    assert found(tmp_path, {'split.php': text}) == []


def test_split_with_the_same_made_classes_in_both_is_not_abstract_factory(tmp_path):
    """Both factories make the same reader and the same writer: one family, not two."""
    text = SPLIT.replace("return new XmlReader();", "return new CsvReader();") \
                .replace("$made = new XmlWriter();", "$made = new CsvWriter();")
    assert found(tmp_path, {'split.php': text}) == []


def test_split_with_a_method_giving_a_string_is_not_abstract_factory(tmp_path):
    """A method giving a string is not a making interface, so only one is shared."""
    text = SPLIT.replace("public function createWriter(): Writer;",
                         "public function createWriter(): string;") \
                .replace("public function createWriter(): Writer { return new CsvWriter(); }",
                         "public function createWriter(): string { return 'csv'; }") \
                .replace("public function createWriter(): Writer { $made = new XmlWriter(); return $made; }",
                         "public function createWriter(): string { return 'xml'; }")
    assert found(tmp_path, {'split.php': text}) == []


def test_split_with_one_factory_is_not_abstract_factory(tmp_path):
    """Two factories are needed, even when one answers for both interfaces."""
    text = SPLIT[:SPLIT.index('class XmlFactory')]
    assert found(tmp_path, {'split.php': text}) == []


def test_split_factories_inheriting_a_making_method(tmp_path):
    """A making method inherited from a parent answers for the concrete factory."""
    text = '''<?php
namespace App;
interface Reader {}
interface Writer {}
interface ReaderFactory {
    public function createReader(): Reader;
}
interface WriterFactory {
    public function createWriter(): Writer;
}
class CsvReader implements Reader {}
class CsvWriter implements Writer {}
class XmlReader implements Reader {}
class XmlWriter implements Writer {}
abstract class CsvBase implements ReaderFactory {
    public function createReader(): Reader { return new CsvReader(); }
}
abstract class XmlBase implements ReaderFactory {
    public function createReader(): Reader { return new XmlReader(); }
}
class CsvFactory extends CsvBase implements WriterFactory {
    public function createWriter(): Writer { return new CsvWriter(); }
}
class XmlFactory extends XmlBase implements WriterFactory {
    public function createWriter(): Writer { return new XmlWriter(); }
}
'''
    assert found(tmp_path, {'split.php': text}) == [
        ('App.ReaderFactory', ['ReaderFactory', 'CsvFactory', 'XmlFactory'], 16)]


def test_split_is_not_reported_when_a_single_interface_gives_the_find(tmp_path):
    """A second shared interface does not report the same two factories twice."""
    extra = '''
interface ExtraFactory {
    public function createExtra(): Extra;
}
class Extra implements Extra {}
class ExtraTwo implements Extra {}
'''
    text = FACTORY.replace("class FactoryOne implements Factory {",
                           extra + "class FactoryOne implements Factory, ExtraFactory {")
    text = text.replace("class FactoryTwo implements Factory {",
                        "class FactoryTwo implements Factory, ExtraFactory {")
    text = text.replace(
        "    public function createProductB(): ProductB { return new ConcreteProductB(); }\n}",
        "    public function createProductB(): ProductB { return new ConcreteProductB(); }\n"
        "    public function createExtra(): Extra { return new Extra(); }\n}")
    text = text.replace(
        "    public function createProductB(): ProductB { return new ProductB2(); }\n}",
        "    public function createProductB(): ProductB { return new ProductB2(); }\n"
        "    public function createExtra(): Extra { return new ExtraTwo(); }\n}")
    assert found(tmp_path, {'factory.php': text}) == [
        ('App.Factory', ['Factory', 'FactoryOne', 'FactoryTwo'], 24)]


CHAIN = '''<?php
namespace App;
interface Alpha {}
interface Beta {}
interface Delta {}
interface Gamma {}
interface AlphaFactory {
    public function createAlpha(): Alpha;
}
interface BetaFactory {
    public function createBeta(): Beta;
}
interface DeltaFactory {
    public function createDelta(): Delta;
}
interface GammaFactory {
    public function createGamma(): Gamma;
}
class AAlpha implements Alpha {}
class ABeta implements Beta {}
class BAlpha implements Alpha {}
class BBeta implements Beta {}
class BDelta implements Delta {}
class BGamma implements Gamma {}
class CDelta implements Delta {}
class CGamma implements Gamma {}
class AFactory implements AlphaFactory, BetaFactory {
    public function createAlpha(): Alpha { return new AAlpha(); }
    public function createBeta(): Beta { return new ABeta(); }
}
class BFactory implements AlphaFactory, BetaFactory, DeltaFactory, GammaFactory {
    public function createAlpha(): Alpha { return new BAlpha(); }
    public function createBeta(): Beta { return new BBeta(); }
    public function createDelta(): Delta { return new BDelta(); }
    public function createGamma(): Gamma { return new BGamma(); }
}
class CFactory implements DeltaFactory, GammaFactory {
    public function createDelta(): Delta { return new CDelta(); }
    public function createGamma(): Gamma { return new CGamma(); }
}
'''


def test_split_chain_of_factories_is_one_find(tmp_path):
    """A shares two interfaces with B, B shares two others with C, A and C share
    none: one family, one find with three factories."""
    assert found(tmp_path, {'chain.php': CHAIN}) == [
        ('App.AlphaFactory', ['AlphaFactory', 'AFactory', 'BFactory', 'CFactory'], 28)]


def test_split_chain_result_does_not_depend_on_file_order(tmp_path):
    """The same chain with the factories written in the other order gives the
    same find (name and parts; only the first made line moves)."""
    head, rest = CHAIN.split('class AFactory', 1)
    factories = rest.split('class BFactory', 1)
    a_block = 'class AFactory' + factories[0]
    b_and_c = 'class BFactory' + factories[1]
    b_block, c_block = b_and_c.split('class CFactory', 1)
    reversed_text = head + 'class CFactory' + c_block + b_block + a_block
    forward = found(tmp_path, {'chain.php': CHAIN})
    backward = found(tmp_path, {'chain.php': reversed_text})
    assert len(forward) == 1 and len(backward) == 1
    assert (forward[0][0], forward[0][1]) == (backward[0][0], backward[0][1])


def test_split_making_only_an_iterator_over_itself_is_not_a_kind(tmp_path):
    """A method giving an iterator over the factory itself makes no kind of its own."""
    text = '''<?php
namespace App;
interface Reader {}
interface Cursor extends Iterator {}
interface ReaderFactory {
    public function createReader(): Reader;
}
interface CursorFactory {
    public function createCursor(): Cursor;
}
class ShopReader implements Reader {}
class ShopCursor implements Cursor {}
class CatalogReader implements Reader {}
class CatalogCursor implements Cursor {}
class Shop implements ReaderFactory, CursorFactory {
    public function createReader(): Reader { return new ShopReader(); }
    public function createCursor(): Cursor { return new ShopCursor(); }
}
class Catalog implements ReaderFactory, CursorFactory {
    public function createReader(): Reader { return new CatalogReader(); }
    public function createCursor(): Cursor { return new CatalogCursor(); }
}
'''
    assert found(tmp_path, {'split.php': text}) == []


def test_split_making_itself_is_not_a_kind(tmp_path):
    """A method giving the factory class itself makes no kind of its own."""
    text = '''<?php
namespace App;
interface Reader {}
interface Copy {}
interface ReaderFactory {
    public function createReader(): Reader;
}
interface CopyFactory {
    public function createCopy(): Copy;
}
class ShopReader implements Reader {}
class CatalogReader implements Reader {}
class Shop implements ReaderFactory, CopyFactory {
    public function createReader(): Reader { return new ShopReader(); }
    public function createCopy(): Copy { return new Shop(); }
}
class Catalog implements ReaderFactory, CopyFactory {
    public function createReader(): Reader { return new CatalogReader(); }
    public function createCopy(): Copy { return new Catalog(); }
}
'''
    assert found(tmp_path, {'split.php': text}) == []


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
