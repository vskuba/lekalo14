"""Proves the abstract factory sign on small Java and C# sources."""
import json
from pathlib import Path

from lekalo14_analyzer.trees import scan_tree


def test_abstract_factory_words_live_in_php_and_cs_only(tmp_path):
    """No true find in Java, so Java has no abstract_factory words; PHP and C# keep them."""
    data = json.loads((Path(__file__).resolve().parents[2] / 'patterns.json').read_text(encoding='utf-8'))
    kinds = {lang: {entry['kind'] for entry in entries} for lang, entries in data['signs'].items()}
    assert 'abstract_factory' not in kinds['java']
    assert 'abstract_factory' in kinds['php']
    assert 'abstract_factory' in kinds['cs']


def found(tmp_path, lang, files, kind='abstract_factory'):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return [(g['name'], sorted(p.split('.')[-1] for p in g['parts']), g['line'])
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind]


def test_java_abstract_factory(tmp_path):
    text = '''
interface Factory { Weapon makeWeapon(); Shield makeShield(); }
class Weapon {}
class Shield {}
class WarFactory implements Factory {
    public Weapon makeWeapon() { return new Weapon(); }
    public Shield makeShield() { return new Shield(); }
}
class PeaceFactory implements Factory {
    public Weapon makeWeapon() { return new Weapon(); }
    public Shield makeShield() { return new Shield(); }
}'''
    # both makers make the same classes: not an abstract factory
    assert found(tmp_path, 'java', {'Factory.java': text}) == []
    text2 = text.replace('class Shield {}', 'class Shield {}\nclass PeaceShield {}') \
                .replace('public Shield makeShield() { return new Shield(); }\n}\nclass PeaceFactory',
                           'public Shield makeShield() { return new Shield(); }\n}\nclass PeaceFactory') \
                .replace('class PeaceFactory implements Factory {\n    public Weapon makeWeapon() { return new Weapon(); }\n    public Shield makeShield() { return new Shield(); }',
                           'class PeaceFactory implements Factory {\n    public Weapon makeWeapon() { return new PeaceWeapon(); }\n    public Shield makeShield() { return new PeaceShield(); }') \
                .replace('class Weapon {}', 'class Weapon {}\nclass PeaceWeapon {}')
    assert found(tmp_path, 'java', {'Factory.java': text2}) == [
        ('Factory', ['Factory', 'PeaceFactory', 'WarFactory'], 8)]


def test_csharp_abstract_factory(tmp_path):
    text = '''
public interface IFactory { IWeapon MakeWeapon(); IShield MakeShield(); }
public interface IWeapon {}
public interface IShield {}
public class WarWeapon : IWeapon {}
public class WarShield : IShield {}
public class PeaceWeapon : IWeapon {}
public class PeaceShield : IShield {}
public class WarFactory : IFactory {
    public IWeapon MakeWeapon() { return new WarWeapon(); }
    public IShield MakeShield() { return new WarShield(); }
}
public class PeaceFactory : IFactory {
    public IWeapon MakeWeapon() { return new PeaceWeapon(); }
    public IShield MakeShield() { return new PeaceShield(); }
}'''
    assert found(tmp_path, 'cs', {'Factory.cs': text}) == [
        ('IFactory', ['IFactory', 'PeaceFactory', 'WarFactory'], 10)]


def test_abstract_factory_one_kind_only_is_not_factory(tmp_path):
    text = '''
interface SessionFactory { Session open(); Configuration getConfiguration(); }
public class DefaultSessionFactory implements SessionFactory {
    public Session open() { return new DefaultSession(); }
    public Configuration getConfiguration() { return new Configuration(); }
}
public class OtherFactory implements SessionFactory {
    public Session open() { return new OtherSession(); }
    public Configuration getConfiguration() { return new Configuration(); }
}
class DefaultSession implements Session {}
class OtherSession implements Session {}
class Configuration {}
interface Session {}'''
    # both factories make only one kind of their own (Session); Configuration is shared
    assert found(tmp_path, 'java', {'Factory.java': text}) == []


JAVA_SPLIT = '''
interface Reader {}
interface Writer {}
interface ReaderFactory { Reader createReader(); }
interface WriterFactory { Writer createWriter(); }
class CsvReader implements Reader {}
class CsvWriter implements Writer {}
class XmlReader implements Reader {}
class XmlWriter implements Writer {}
class CsvFactory implements ReaderFactory, WriterFactory {
    public Reader createReader() { return new CsvReader(); }
    public Writer createWriter() { return new CsvWriter(); }
}
class XmlFactory implements ReaderFactory, WriterFactory {
    public Reader createReader() { return new XmlReader(); }
    public Writer createWriter() { return new XmlWriter(); }
}'''


def test_java_split_contract_over_two_interfaces(tmp_path):
    """Two one-method interfaces, the same two factories answering for both."""
    assert found(tmp_path, 'java', {'Split.java': JAVA_SPLIT}) == [
        ('ReaderFactory', ['CsvFactory', 'ReaderFactory', 'XmlFactory'], 11)]


JAVA_CHAIN = '''
interface Alpha {}
interface Beta {}
interface Delta {}
interface Gamma {}
interface AlphaFactory { Alpha createAlpha(); }
interface BetaFactory { Beta createBeta(); }
interface DeltaFactory { Delta createDelta(); }
interface GammaFactory { Gamma createGamma(); }
class AAlpha implements Alpha {}
class ABeta implements Beta {}
class BAlpha implements Alpha {}
class BBeta implements Beta {}
class BDelta implements Delta {}
class BGamma implements Gamma {}
class CDelta implements Delta {}
class CGamma implements Gamma {}
class AFactory implements AlphaFactory, BetaFactory {
    public Alpha createAlpha() { return new AAlpha(); }
    public Beta createBeta() { return new ABeta(); }
}
class BFactory implements AlphaFactory, BetaFactory, DeltaFactory, GammaFactory {
    public Alpha createAlpha() { return new BAlpha(); }
    public Beta createBeta() { return new BBeta(); }
    public Delta createDelta() { return new BDelta(); }
    public Gamma createGamma() { return new BGamma(); }
}
class CFactory implements DeltaFactory, GammaFactory {
    public Delta createDelta() { return new CDelta(); }
    public Gamma createGamma() { return new CGamma(); }
}'''


def test_java_split_chain_of_factories_is_one_find(tmp_path):
    """A shares two interfaces with B, B shares two others with C, A and C share
    none: one family, one find with three factories."""
    assert found(tmp_path, 'java', {'Chain.java': JAVA_CHAIN}) == [
        ('AlphaFactory', ['AFactory', 'AlphaFactory', 'BFactory', 'CFactory'], 19)]


def test_java_split_chain_result_does_not_depend_on_file_order(tmp_path):
    """The same chain with the factories written in the other order gives the
    same find (name and parts; only the first made line moves)."""
    head, rest = JAVA_CHAIN.split('class AFactory', 1)
    a_block = 'class AFactory' + rest.split('class BFactory', 1)[0]
    b_and_c = 'class BFactory' + rest.split('class BFactory', 1)[1]
    b_block, c_block = b_and_c.split('class CFactory', 1)
    c_block = 'class CFactory' + b_and_c.split('class CFactory', 1)[1]
    reversed_text = head + c_block + b_block + a_block
    forward = found(tmp_path, 'java', {'Chain.java': JAVA_CHAIN})
    backward = found(tmp_path, 'java', {'Chain.java': reversed_text})
    assert len(forward) == 1 and len(backward) == 1
    assert (forward[0][0], forward[0][1]) == (backward[0][0], backward[0][1])


def test_java_split_making_only_an_iterator_over_itself_is_not_a_kind(tmp_path):
    """A method giving an iterator over the factory itself makes no kind of its own."""
    text = '''
import java.util.Iterator;
interface Reader {}
interface Cursor extends Iterator {}
interface ReaderFactory { Reader createReader(); }
interface CursorFactory { Cursor createCursor(); }
class ShopReader implements Reader {}
class ShopCursor implements Cursor {}
class CatalogReader implements Reader {}
class CatalogCursor implements Cursor {}
class Shop implements ReaderFactory, CursorFactory {
    public Reader createReader() { return new ShopReader(); }
    public Cursor createCursor() { return new ShopCursor(); }
}
class Catalog implements ReaderFactory, CursorFactory {
    public Reader createReader() { return new CatalogReader(); }
    public Cursor createCursor() { return new CatalogCursor(); }
}'''
    assert found(tmp_path, 'java', {'Split.java': text}) == []


def test_java_split_making_itself_is_not_a_kind(tmp_path):
    """A method giving the factory class itself makes no kind of its own."""
    text = '''
interface Reader {}
interface Copy {}
interface ReaderFactory { Reader createReader(); }
interface CopyFactory { Copy createCopy(); }
class ShopReader implements Reader {}
class CatalogReader implements Reader {}
class Shop implements ReaderFactory, CopyFactory {
    public Reader createReader() { return new ShopReader(); }
    public Copy createCopy() { return new Shop(); }
}
class Catalog implements ReaderFactory, CopyFactory {
    public Reader createReader() { return new CatalogReader(); }
    public Copy createCopy() { return new Catalog(); }
}'''
    assert found(tmp_path, 'java', {'Split.java': text}) == []


def test_java_split_one_shared_interface_only(tmp_path):
    """Both factories answer for the reader only."""
    text = JAVA_SPLIT.replace('implements ReaderFactory, WriterFactory {', 'implements ReaderFactory {')
    text = text.replace('    public Writer createWriter() { return new CsvWriter(); }\n', '')
    text = text.replace('    public Writer createWriter() { return new XmlWriter(); }\n', '')
    assert found(tmp_path, 'java', {'Split.java': text}) == []


def test_java_split_same_made_classes(tmp_path):
    """Both factories make the same reader and the same writer: one family, not two."""
    text = JAVA_SPLIT.replace('return new XmlReader();', 'return new CsvReader();') \
                      .replace('return new XmlWriter();', 'return new CsvWriter();')
    assert found(tmp_path, 'java', {'Split.java': text}) == []


def test_java_split_method_giving_a_string(tmp_path):
    """A method giving a string is not a making interface, so only one is shared."""
    text = JAVA_SPLIT.replace('interface WriterFactory { Writer createWriter(); }',
                              'interface WriterFactory { String createWriter(); }') \
                      .replace('public Writer createWriter() { return new CsvWriter(); }',
                               'public String createWriter() { return "csv"; }') \
                      .replace('public Writer createWriter() { return new XmlWriter(); }',
                               'public String createWriter() { return "xml"; }')
    assert found(tmp_path, 'java', {'Split.java': text}) == []


def test_java_split_one_factory(tmp_path):
    """Two factories are needed, even when one answers for both interfaces."""
    assert found(tmp_path, 'java', {'Split.java': JAVA_SPLIT[:JAVA_SPLIT.index('class XmlFactory')]}) == []


def test_java_split_inheriting_a_making_method(tmp_path):
    """A making method inherited from a parent answers for the concrete factory."""
    text = '''
interface Reader {}
interface Writer {}
interface ReaderFactory { Reader createReader(); }
interface WriterFactory { Writer createWriter(); }
class CsvReader implements Reader {}
class CsvWriter implements Writer {}
class XmlReader implements Reader {}
class XmlWriter implements Writer {}
abstract class CsvBase implements ReaderFactory {
    public Reader createReader() { return new CsvReader(); }
}
abstract class XmlBase implements ReaderFactory {
    public Reader createReader() { return new XmlReader(); }
}
class CsvFactory extends CsvBase implements WriterFactory {
    public Writer createWriter() { return new CsvWriter(); }
}
class XmlFactory extends XmlBase implements WriterFactory {
    public Writer createWriter() { return new XmlWriter(); }
}'''
    assert found(tmp_path, 'java', {'Split.java': text}) == [
        ('ReaderFactory', ['CsvFactory', 'ReaderFactory', 'XmlFactory'], 11)]


def test_java_split_not_reported_when_a_single_interface_gives_the_find(tmp_path):
    """A second shared interface does not report the same two factories twice."""
    text = '''
interface Weapon {}
interface Shield {}
interface Extra {}
interface Factory { Weapon makeWeapon(); Shield makeShield(); }
interface ExtraFactory { Extra makeExtra(); }
class WarWeapon implements Weapon {}
class WarShield implements Shield {}
class WarExtra implements Extra {}
class PeaceWeapon implements Weapon {}
class PeaceShield implements Shield {}
class PeaceExtra implements Extra {}
class WarFactory implements Factory, ExtraFactory {
    public Weapon makeWeapon() { return new WarWeapon(); }
    public Shield makeShield() { return new WarShield(); }
    public Extra makeExtra() { return new WarExtra(); }
}
class PeaceFactory implements Factory, ExtraFactory {
    public Weapon makeWeapon() { return new PeaceWeapon(); }
    public Shield makeShield() { return new PeaceShield(); }
    public Extra makeExtra() { return new PeaceExtra(); }
}'''
    assert found(tmp_path, 'java', {'Split.java': text}) == [
        ('Factory', ['Factory', 'PeaceFactory', 'WarFactory'], 14)]


CS_SPLIT = '''
public interface IReader {}
public interface IWriter {}
public interface IReaderFactory { IReader CreateReader(); }
public interface IWriterFactory { IWriter CreateWriter(); }
public class CsvReader : IReader {}
public class CsvWriter : IWriter {}
public class XmlReader : IReader {}
public class XmlWriter : IWriter {}
public class CsvFactory : IReaderFactory, IWriterFactory {
    public IReader CreateReader() { return new CsvReader(); }
    public IWriter CreateWriter() { return new CsvWriter(); }
}
public class XmlFactory : IReaderFactory, IWriterFactory {
    public IReader CreateReader() { return new XmlReader(); }
    public IWriter CreateWriter() { return new XmlWriter(); }
}'''


def test_cs_split_contract_over_two_interfaces(tmp_path):
    """Two one-method interfaces, the same two factories answering for both."""
    assert found(tmp_path, 'cs', {'Split.cs': CS_SPLIT}) == [
        ('IReaderFactory', ['CsvFactory', 'IReaderFactory', 'XmlFactory'], 11)]


CS_CHAIN = '''
public interface IAlpha {}
public interface IBeta {}
public interface IDelta {}
public interface IGamma {}
public interface IAlphaFactory { IAlpha CreateAlpha(); }
public interface IBetaFactory { IBeta CreateBeta(); }
public interface IDeltaFactory { IDelta CreateDelta(); }
public interface IGammaFactory { IGamma CreateGamma(); }
public class AAlpha : IAlpha {}
public class ABeta : IBeta {}
public class BAlpha : IAlpha {}
public class BBeta : IBeta {}
public class BDelta : IDelta {}
public class BGamma : IGamma {}
public class CDelta : IDelta {}
public class CGamma : IGamma {}
public class AFactory : IAlphaFactory, IBetaFactory {
    public IAlpha CreateAlpha() { return new AAlpha(); }
    public IBeta CreateBeta() { return new ABeta(); }
}
public class BFactory : IAlphaFactory, IBetaFactory, IDeltaFactory, IGammaFactory {
    public IAlpha CreateAlpha() { return new BAlpha(); }
    public IBeta CreateBeta() { return new BBeta(); }
    public IDelta CreateDelta() { return new BDelta(); }
    public IGamma CreateGamma() { return new BGamma(); }
}
public class CFactory : IDeltaFactory, IGammaFactory {
    public IDelta CreateDelta() { return new CDelta(); }
    public IGamma CreateGamma() { return new CGamma(); }
}'''


def test_cs_split_chain_of_factories_is_one_find(tmp_path):
    """A shares two interfaces with B, B shares two others with C, A and C share
    none: one family, one find with three factories."""
    assert found(tmp_path, 'cs', {'Chain.cs': CS_CHAIN}) == [
        ('IAlphaFactory', ['AFactory', 'BFactory', 'CFactory', 'IAlphaFactory'], 19)]


def test_cs_split_chain_result_does_not_depend_on_file_order(tmp_path):
    """The same chain with the factories written in the other order gives the
    same find (name and parts; only the first made line moves)."""
    head, rest = CS_CHAIN.split('public class AFactory', 1)
    a_block = 'public class AFactory' + rest.split('public class BFactory', 1)[0]
    b_and_c = 'public class BFactory' + rest.split('public class BFactory', 1)[1]
    b_block, c_block = b_and_c.split('public class CFactory', 1)
    c_block = 'public class CFactory' + b_and_c.split('public class CFactory', 1)[1]
    reversed_text = head + c_block + b_block + a_block
    forward = found(tmp_path, 'cs', {'Chain.cs': CS_CHAIN})
    backward = found(tmp_path, 'cs', {'Chain.cs': reversed_text})
    assert len(forward) == 1 and len(backward) == 1
    assert (forward[0][0], forward[0][1]) == (backward[0][0], backward[0][1])


def test_cs_split_making_only_an_iterator_over_itself_is_not_a_kind(tmp_path):
    """A method giving an iterator over the factory itself makes no kind of its own."""
    text = '''
public interface IReader {}
public interface ICursor : IEnumerator {}
public interface IReaderFactory { IReader CreateReader(); }
public interface ICursorFactory { ICursor CreateCursor(); }
public class ShopReader : IReader {}
public class ShopCursor : ICursor {}
public class CatalogReader : IReader {}
public class CatalogCursor : ICursor {}
public class Shop : IReaderFactory, ICursorFactory {
    public IReader CreateReader() { return new ShopReader(); }
    public ICursor CreateCursor() { return new ShopCursor(); }
}
public class Catalog : IReaderFactory, ICursorFactory {
    public IReader CreateReader() { return new CatalogReader(); }
    public ICursor CreateCursor() { return new CatalogCursor(); }
}'''
    assert found(tmp_path, 'cs', {'Split.cs': text}) == []


def test_cs_split_making_itself_is_not_a_kind(tmp_path):
    """A method giving the factory class itself makes no kind of its own."""
    text = '''
public interface IReader {}
public interface ICopy {}
public interface IReaderFactory { IReader CreateReader(); }
public interface ICopyFactory { ICopy CreateCopy(); }
public class ShopReader : IReader {}
public class CatalogReader : IReader {}
public class Shop : IReaderFactory, ICopyFactory {
    public IReader CreateReader() { return new ShopReader(); }
    public ICopy CreateCopy() { return new Shop(); }
}
public class Catalog : IReaderFactory, ICopyFactory {
    public IReader CreateReader() { return new CatalogReader(); }
    public ICopy CreateCopy() { return new Catalog(); }
}'''
    assert found(tmp_path, 'cs', {'Split.cs': text}) == []


def test_cs_split_one_shared_interface_only(tmp_path):
    """Both factories answer for the reader only."""
    text = CS_SPLIT.replace(': IReaderFactory, IWriterFactory {', ': IReaderFactory {')
    text = text.replace('    public IWriter CreateWriter() { return new CsvWriter(); }\n', '')
    text = text.replace('    public IWriter CreateWriter() { return new XmlWriter(); }\n', '')
    assert found(tmp_path, 'cs', {'Split.cs': text}) == []


def test_cs_split_same_made_classes(tmp_path):
    """Both factories make the same reader and the same writer: one family, not two."""
    text = CS_SPLIT.replace('return new XmlReader();', 'return new CsvReader();') \
                    .replace('return new XmlWriter();', 'return new CsvWriter();')
    assert found(tmp_path, 'cs', {'Split.cs': text}) == []


def test_cs_split_method_giving_a_string(tmp_path):
    """A method giving a string is not a making interface, so only one is shared."""
    text = CS_SPLIT.replace('public interface IWriterFactory { IWriter CreateWriter(); }',
                            'public interface IWriterFactory { string CreateWriter(); }') \
                    .replace('public IWriter CreateWriter() { return new CsvWriter(); }',
                             'public string CreateWriter() { return "csv"; }') \
                    .replace('public IWriter CreateWriter() { return new XmlWriter(); }',
                             'public string CreateWriter() { return "xml"; }')
    assert found(tmp_path, 'cs', {'Split.cs': text}) == []


def test_cs_split_one_factory(tmp_path):
    """Two factories are needed, even when one answers for both interfaces."""
    assert found(tmp_path, 'cs', {'Split.cs': CS_SPLIT[:CS_SPLIT.index('public class XmlFactory')]}) == []


def test_cs_split_inheriting_a_making_method(tmp_path):
    """A making method inherited from a parent answers for the concrete factory."""
    text = '''
public interface IReader {}
public interface IWriter {}
public interface IReaderFactory { IReader CreateReader(); }
public interface IWriterFactory { IWriter CreateWriter(); }
public class CsvReader : IReader {}
public class CsvWriter : IWriter {}
public class XmlReader : IReader {}
public class XmlWriter : IWriter {}
public abstract class CsvBase : IReaderFactory {
    public IReader CreateReader() { return new CsvReader(); }
}
public abstract class XmlBase : IReaderFactory {
    public IReader CreateReader() { return new XmlReader(); }
}
public class CsvFactory : CsvBase, IWriterFactory {
    public IWriter CreateWriter() { return new CsvWriter(); }
}
public class XmlFactory : XmlBase, IWriterFactory {
    public IWriter CreateWriter() { return new XmlWriter(); }
}'''
    assert found(tmp_path, 'cs', {'Split.cs': text}) == [
        ('IReaderFactory', ['CsvFactory', 'IReaderFactory', 'XmlFactory'], 11)]
