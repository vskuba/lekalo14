"""Proves the null object sign on small Java and C# sources."""
from lekalo14_analyzer.trees import scan_tree


def found(tmp_path, lang, files, kind='null_object'):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return [(g['name'], sorted(p.split('.')[-1] for p in g['parts']), g['line'])
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind]


def test_java_null_object(tmp_path):
    text = '''
interface Worker { boolean doWork(); String name(); }
class NullWorker implements Worker {
    public boolean doWork() { return false; }
    public String name() { return null; }
}
class RealWorker implements Worker {
    public boolean doWork() { System.out.println("work"); return true; }
    public String name() { return "real"; }
}'''
    assert found(tmp_path, 'java', {'Worker.java': text}) == [
        ('NullWorker', ['NullWorker', 'Worker'], 4)]


def test_java_giving_back_argument_is_work(tmp_path):
    text = '''
interface Worker { String echo(String s); boolean doWork(); }
class NullWorker implements Worker {
    public String echo(String s) { return s; }
    public boolean doWork() { return false; }
}
class RealWorker implements Worker {
    public String echo(String s) { return s + "!"; }
    public boolean doWork() { return true; }
}'''
    assert found(tmp_path, 'java', {'Worker.java': text}) == []


def test_csharp_null_object(tmp_path):
    text = '''
public interface IWorker { bool DoWork(); string Name(); }
public class NullWorker : IWorker {
    public bool DoWork() => false;
    public string Name() => null;
}
public class RealWorker : IWorker {
    public bool DoWork() { System.Console.WriteLine("work"); return true; }
    public string Name() => "real";
}'''
    assert found(tmp_path, 'cs', {'Worker.cs': text}) == [
        ('NullWorker', ['IWorker', 'NullWorker'], 4)]


def test_null_object_with_work_of_its_own_is_not_null(tmp_path):
    text = '''
interface Transformer { object? Transform(object? value); }
public class Cache : Transformer {
    public object? Transform(object? value) { return null; }
    public object Lookup(object value) { return value; }
}'''
    assert found(tmp_path, 'cs', {'Cache.cs': text}) == []


def test_java_null_object_with_throwing_constructors_is_not_one(tmp_path):
    text = '''
interface Worker { boolean doWork(); String name(); }
class UnsupportedWorker implements Worker {
    public UnsupportedWorker(String name) { throw new IllegalStateException("not supported"); }
    public boolean doWork() { return false; }
    public String name() { return null; }
}
class RealWorker implements Worker {
    public boolean doWork() { System.out.println("work"); return true; }
    public String name() { return "real"; }
}'''
    assert found(tmp_path, 'java', {'Worker.java': text}) == []


def test_csharp_null_object_made_value_is_work_but_empty_collection_is_neutral(tmp_path):
    text = '''
    public interface IDbProvider {
        string ConnectionString { get; }
        object Metadata { get; }
        object CreateCommand();
        void Shutdown();
    }
    public class MadeProvider : IDbProvider {
        public string ConnectionString => "";
        public object Metadata => new();
        public object CreateCommand() => null;
        public void Shutdown() { }
    }
    public class EmptyListProvider : IDbProvider {
        public string ConnectionString => "";
        public object Metadata => new System.Collections.Generic.List<object>();
        public object CreateCommand() => null;
        public void Shutdown() { }
    }
    public class RealProvider : IDbProvider {
        public string ConnectionString => "server";
        public object Metadata => new object();
        public object CreateCommand() { return new object(); }
        public void Shutdown() { }
    }'''
    # MadeProvider falls: `new()` makes a value with content. EmptyListProvider
    # stays: an empty collection is neutral.
    assert found(tmp_path, 'cs', {'DbProvider.cs': text}) == [
        ('EmptyListProvider', ['EmptyListProvider', 'IDbProvider'], 15)]


def test_null_object_crowd_of_three_empties_is_no_null_object(tmp_path):
    text = '''
    interface Worker { boolean doWork(); }
    class EmptyOne implements Worker {
        public boolean doWork() { return false; }
    }
    class EmptyTwo implements Worker {
        public boolean doWork() { return false; }
    }
    class EmptyThree implements Worker {
        public boolean doWork() { return false; }
    }
    class RealWorker implements Worker {
        public boolean doWork() { System.out.println("work"); return true; }
    }'''
    assert found(tmp_path, 'java', {'Worker.java': text}) == []


def test_null_object_at_most_two_empties_stays(tmp_path):
    text = '''
    interface Worker { boolean doWork(); }
    class EmptyOne implements Worker {
        public boolean doWork() { return false; }
    }
    class EmptyTwo implements Worker {
        public boolean doWork() { return false; }
    }
    class RealWorker implements Worker {
        public boolean doWork() { System.out.println("work"); return true; }
    }'''
    assert found(tmp_path, 'java', {'Worker.java': text}) == [
        ('EmptyOne', ['EmptyOne', 'Worker'], 4),
        ('EmptyTwo', ['EmptyTwo', 'Worker'], 7)]


def test_null_object_inherited_empty_body_counts_in_the_crowd(tmp_path):
    text = '''
    interface Worker { boolean doWork(); }
    class BaseEmpty implements Worker {
        public boolean doWork() { return false; }
    }
    class ChildEmpty extends BaseEmpty { }
    class ThirdEmpty implements Worker {
        public boolean doWork() { return false; }
    }
    class RealWorker implements Worker {
        public boolean doWork() { System.out.println("work"); return true; }
    }'''
    # BaseEmpty, ChildEmpty (inherits the empty body) and ThirdEmpty are
    # three empties of one contract, so the crowd goes.
    assert found(tmp_path, 'java', {'Worker.java': text}) == []


def test_csharp_null_object_with_one_live_constructor_is_still_one(tmp_path):
    text = '''
public interface IWorker { bool DoWork(); string Name(); }
public class NullWorker : IWorker {
    public NullWorker() { }
    public NullWorker(string name) { throw new System.NotSupportedException(); }
    public bool DoWork() => false;
    public string Name() => null;
}
public class RealWorker : IWorker {
    public bool DoWork() { System.Console.WriteLine("work"); return true; }
    public string Name() => "real";
}'''
    assert found(tmp_path, 'cs', {'Worker.cs': text}) == [
        ('NullWorker', ['IWorker', 'NullWorker'], 6)]
