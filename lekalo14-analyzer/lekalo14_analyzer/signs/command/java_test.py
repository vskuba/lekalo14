"""Proves the command sign on small Java sources."""


def test_java_command_loop(tmp_path, found):
    text = '''
import java.util.*;
interface Command { void execute(); }
class LightOn implements Command { public LightOn(String room) {} public void execute() {} }
class LightOff implements Command { public LightOff(String room) {} public void execute() {} }
public class Invoker {
    private List<Command> queue = new ArrayList<>();
    public void add(Command command) { queue.add(command); }
    public void runAll() { for (Command one : queue) { one.execute(); } }
}'''
    assert found(tmp_path, {'Invoker.java': text}) == [
        ('Command', ['Command', 'Invoker', 'LightOff', 'LightOn'], 9)]


def test_java_single_command_set_by_method(tmp_path, found):
    text = '''
interface Command { void execute(); }
class LightOn implements Command { public LightOn(String room) {} public void execute() {} }
class LightOff implements Command { public LightOff(String room) {} public void execute() {} }
public class Invoker {
    private Command current;
    public void set(Command command) { this.current = command; }
    public void run() { current.execute(); }
}'''
    assert found(tmp_path, {'Invoker.java': text}) == [
        ('Command', ['Command', 'Invoker', 'LightOff', 'LightOn'], 8)]


def test_command_implementers_with_their_own_public_work_are_not_commands(tmp_path, found):
    text = '''
import java.util.*;
interface Task { void run(); }
class Whole implements Task {
    public Whole(String name) {}
    public void run() {}
}
class Worker implements Task {
    public Worker(String name) {}
    public void run() {}
    public void restart() { System.out.println("restart"); }
}
class Manager implements Task {
    public Manager(String name) {}
    public void run() {}
    public void flush() { System.out.println("flush"); }
}
public class Invoker {
    private List<Task> tasks = new ArrayList<>();
    public void add(Task task) { tasks.add(task); }
    public void runAll() { for (Task one : tasks) { one.run(); } }
}'''
    assert found(tmp_path, {'Invoker.java': text}) == []


def test_command_accessors_and_object_overrides_are_still_whole_work(tmp_path, found):
    text = '''
import java.util.*;
interface Task { void run(); }
class Whole implements Task {
    private int level;
    public Whole(int level) { this.level = level; }
    public void run() {}
    public int getLevel() { return level; }
    public void setLevel(int level) { this.level = level; }
    public String toString() { return "task"; }
}
class Second implements Task {
    public Second(String name) {}
    public void run() {}
}
public class Invoker {
    private List<Task> tasks = new ArrayList<>();
    public void add(Task task) { tasks.add(task); }
    public void runAll() { for (Task one : tasks) { one.run(); } }
}'''
    assert found(tmp_path, {'Invoker.java': text}) == [
        ('Task', ['Invoker', 'Second', 'Task', 'Whole'], 19)]
