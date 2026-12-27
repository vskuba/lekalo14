"""Proves the abstract factory sign on small Java and C# sources."""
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
