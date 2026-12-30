"""Proves the abstract_factory sign on small Java sources."""
from lekalo14_analyzer.trees import scan_tree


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
