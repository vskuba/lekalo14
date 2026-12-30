"""Proves the lazy_load sign on small Java sources."""


def test_java_null_guard_is_lazy_load(tmp_path, found):
    text = '''
public class Service {
    private Helper helper;
    public Helper helper() {
        if (helper == null) { helper = new Helper(); }
        return helper;
    }
}
class Helper {}'''
    assert found(tmp_path, {'Service.java': text}) == [('Service', ['Service'], 4)]


def test_java_unguarded_or_throwing_is_not_lazy_load(tmp_path, found):
    text = '''
public class Service {
    private Helper helper;
    public Helper helper() { return helper; }
}
class Helper {}'''
    assert found(tmp_path, {'Service.java': text}) == []
    text2 = '''
public class Service {
    private Helper helper;
    public Helper helper() {
        if (helper == null) { helper = new Helper(); }
        if (helper == null) { throw new IllegalStateException(); }
        return helper;
    }
}
class Helper {}'''
    assert found(tmp_path, {'Service.java': text2}) == []


def test_lazy_load_copied_list_is_plain_data(tmp_path, found):
    text = '''
import java.util.*;
public class Runner {
    private List<Child> filtered;
    public List<Child> getFiltered() {
        if (filtered == null) {
            filtered = Collections.unmodifiableList(new ArrayList<>(getChildren()));
        }
        return filtered;
    }
    private List<Child> getChildren() { return List.of(); }
}'''
    assert found(tmp_path, {'Runner.java': text}) == []


def test_lazy_load_recomputed_content_is_not_lazy(tmp_path, found):
    text = '''
public class Service {
    private Result result;
    public Result result() {
        if (result == null) { result = new Result(); }
        result.refresh();
        return result;
    }
}
class Result { public void refresh() {} }'''
    assert found(tmp_path, {'Service.java': text}) == []


def test_lazy_load_with_lock_and_validation_stays(tmp_path, found):
    text = '''
public class Service {
    private Helper helper;
    public Helper helper() {
        int level = obtainLock();
        Assert.state(helperAllowed(), "not allowed");
        try {
            if (helper == null) { helper = new Helper(); }
        }
        finally { releaseLock(level); }
        return helper;
    }
    private int obtainLock() { return 0; }
    private void releaseLock(int level) {}
    private boolean helperAllowed() { return true; }
}
class Helper {}'''
    assert found(tmp_path, {'Service.java': text}) == [('Service', ['Service'], 4)]
