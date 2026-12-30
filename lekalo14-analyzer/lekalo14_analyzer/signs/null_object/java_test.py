"""Proves the null_object sign on small Java sources."""


def test_java_null_object(tmp_path, found):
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
    assert found(tmp_path, {'Worker.java': text}) == [
        ('NullWorker', ['NullWorker', 'Worker'], 4)]


def test_java_giving_back_argument_is_work(tmp_path, found):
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
    assert found(tmp_path, {'Worker.java': text}) == []


def test_java_null_object_with_throwing_constructors_is_not_one(tmp_path, found):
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
    assert found(tmp_path, {'Worker.java': text}) == []


def test_null_object_crowd_of_three_empties_is_no_null_object(tmp_path, found):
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
    assert found(tmp_path, {'Worker.java': text}) == []


def test_null_object_at_most_two_empties_stays(tmp_path, found):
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
    assert found(tmp_path, {'Worker.java': text}) == [
        ('EmptyOne', ['EmptyOne', 'Worker'], 4),
        ('EmptyTwo', ['EmptyTwo', 'Worker'], 7)]


def test_null_object_inherited_empty_body_counts_in_the_crowd(tmp_path, found):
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
    assert found(tmp_path, {'Worker.java': text}) == []
