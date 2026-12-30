"""Proves the template_method sign on small Java sources."""


def test_java_template_method_with_two_children(tmp_path, found):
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
    assert found(tmp_path, {'Process.java': text}) == [
        ('Process::run', ['A', 'B', 'Process'], 5)]


def test_java_factory_method_and_constant_step_are_not_template(tmp_path, found):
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
    assert found(tmp_path, {'Process.java': text}) == []
    text2 = text.replace('protected abstract Object step();', 'protected abstract String step();') \
                .replace('protected Object step() { return new Object(); }', 'protected String step() { return "x"; }')
    assert found(tmp_path, {'Process.java': text2}) == []


def test_template_method_one_step_plus_own_work_stays(tmp_path, found):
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
    assert found(tmp_path, {'Validator.java': text}) == [
        ('Validator::isValid', ['GreaterThan', 'LessThan', 'Validator'], 5)]


def test_template_method_one_step_alone_is_not_template(tmp_path, found):
    text = '''
public abstract class Controller {
    public void reset() { onReset(); }
    protected abstract void onReset();
}
public class A extends Controller { protected void onReset() { System.out.println("a"); } }
public class B extends Controller { protected void onReset() { System.out.println("b"); } }'''
    assert found(tmp_path, {'Controller.java': text}) == []


def test_template_method_step_on_another_object_is_not_template(tmp_path, found):
    text = '''
public abstract class Member {
    public void check(Member other) { other.checkStep(); }
    protected abstract void checkStep();
}
public class A extends Member { protected void checkStep() { System.out.println("a"); } }
public class B extends Member { protected void checkStep() { System.out.println("b"); } }'''
    assert found(tmp_path, {'Member.java': text}) == []
