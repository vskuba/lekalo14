"""Proves the template method sign on small Java and C# sources."""
from lekalo14_analyzer.trees import scan_tree


def found(tmp_path, lang, files, kind='template_method'):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return [(g['name'], sorted(p.split('.')[-1] for p in g['parts']), g['line'])
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind]


def test_java_template_method_with_two_children(tmp_path):
    text = '''
public abstract class Process {
    public final void run() {
        open();
        step();
        close();
    }
    protected abstract void step();
    protected void open() {}
    protected void close() {}
}
public class A extends Process {
    protected void step() { System.out.println("a"); }
}
public class B extends Process {
    protected void step() { System.out.println("b"); }
}'''
    assert found(tmp_path, 'java', {'Process.java': text}) == [
        ('Process::run', ['A', 'B', 'Process'], 5)]


def test_java_factory_method_and_constant_step_are_not_template(tmp_path):
    text = '''
public abstract class Process {
    public final void run() { step(); }
    protected abstract Object step();
}
public class A extends Process {
    protected Object step() { return new Object(); }
}
public class B extends Process {
    protected Object step() { return new Object(); }
}'''
    assert found(tmp_path, 'java', {'Process.java': text}) == []
    text2 = text.replace('protected abstract Object step();', 'protected abstract String step();') \
                .replace('protected Object step() { return new Object(); }', 'protected String step() { return "x"; }')
    assert found(tmp_path, 'java', {'Process.java': text2}) == []


def test_csharp_template_method(tmp_path):
    text = '''
public abstract class Process {
    public void Run() { Open(); Step(); Close(); }
    protected abstract void Step();
    protected virtual void Open() {}
    protected virtual void Close() {}
}
public class A : Process { protected override void Step() { System.Console.WriteLine("a"); } }
public class B : Process { protected override void Step() { System.Console.WriteLine("b"); } }'''
    assert found(tmp_path, 'cs', {'Process.cs': text}) == [
        ('Process::Run', ['A', 'B', 'Process'], 3)]


def test_template_method_one_step_plus_own_work_stays(tmp_path):
    # one step called on itself, plus statements of its own (not plain wrapping)
    text = '''
public abstract class Validator {
    public boolean isValid(Object value) {
        if (value == null) return true;
        return !hasError(value);
    }
    protected abstract boolean hasError(Object value);
}
public class GreaterThan extends Validator {
    protected boolean hasError(Object value) { return ((Number) value).doubleValue() < 5; }
}
public class LessThan extends Validator {
    protected boolean hasError(Object value) { return ((Number) value).doubleValue() > 5; }
}'''
    assert found(tmp_path, 'java', {'Validator.java': text}) == [
        ('Validator::isValid', ['GreaterThan', 'LessThan', 'Validator'], 5)]


def test_template_method_one_step_alone_is_not_template(tmp_path):
    text = '''
public abstract class Controller {
    public void reset() { onReset(); }
    protected abstract void onReset();
}
public class A extends Controller { protected void onReset() { System.out.println("a"); } }
public class B extends Controller { protected void onReset() { System.out.println("b"); } }'''
    assert found(tmp_path, 'java', {'Controller.java': text}) == []


def test_template_method_step_on_another_object_is_not_template(tmp_path):
    text = '''
public abstract class Member {
    public void check(Member other) { other.checkStep(); }
    protected abstract void checkStep();
}
public class A extends Member { protected void checkStep() { System.out.println("a"); } }
public class B extends Member { protected void checkStep() { System.out.println("b"); } }'''
    assert found(tmp_path, 'java', {'Member.java': text}) == []
