"""Proves the observer sign on small Java and C# sources."""
import json
from pathlib import Path

from lekalo14_analyzer.trees import scan_tree


def found(tmp_path, lang, files, kind='observer'):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return [(g['name'], sorted(p.split('.')[-1] for p in g['parts']), g['line'])
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind]


JAVA_HEAD = '''
import java.util.*;
interface Listener { void notify(Object event); }
class First implements Listener { public void notify(Object e) {} }
class Second implements Listener { public void notify(Object e) {} }
'''


def test_java_list_of_listeners_is_observer(tmp_path):
    text = JAVA_HEAD + '''
public class Publisher {
    private List<Listener> listeners = new ArrayList<>();
    public void add(Listener listener) { listeners.add(listener); }
    public void send(Object event) { for (Listener one : listeners) { one.notify(event); } }
}'''
    assert found(tmp_path, 'java', {'Pub.java': text}) == [
        ('Publisher', ['First', 'Publisher', 'Second'], 10)]


def test_java_map_of_lists_is_observer(tmp_path):
    text = JAVA_HEAD + '''
public class Publisher {
    private Map<String, List<Listener>> listeners = new HashMap<>();
    public void add(String event, Listener listener) { listeners.get(event).add(listener); }
    public void send(String event) { for (Listener one : listeners.get(event)) { one.notify(event); } }
}'''
    assert found(tmp_path, 'java', {'Pub.java': text}) == [
        ('Publisher', ['First', 'Publisher', 'Second'], 10)]


def test_java_functions_in_a_list_are_observer(tmp_path):
    text = '''
import java.util.*;
public class Bus {
    private List<Runnable> handlers = new ArrayList<>();
    public void on(Runnable handler) { handlers.add(handler); }
    public void emit() { for (Runnable one : handlers) { one.run(); } }
}'''
    assert found(tmp_path, 'java', {'Bus.java': text}) == [('Bus', ['Bus'], 6)]


def test_java_loop_that_gathers_or_stops_is_not_observer(tmp_path):
    for loop in (
        'for (Listener one : listeners) { answers.add(one.notify(event)); }',
        'for (Listener one : listeners) { if (one.notify(event)) { return; } }',
        'for (Listener one : listeners) { return one.notify(event); }',
        'for (Listener one : listeners) { one.notify(event); break; }',
    ):
        text = JAVA_HEAD + f'''
public class Publisher {{
    private List<Listener> listeners = new ArrayList<>();
    public void add(Listener listener) {{ listeners.add(listener); }}
    public void send(Object event) {{ {loop} }}
}}'''
        assert found(tmp_path / str(abs(hash(loop))), 'java', {'Pub.java': text}) == []


def test_java_no_put_or_composite_is_not_observer(tmp_path):
    text = JAVA_HEAD + '''
public class Publisher {
    private List<Listener> listeners = new ArrayList<>();
    public void send(Object event) { for (Listener one : listeners) { one.notify(event); } }
}'''
    assert found(tmp_path, 'java', {'Pub.java': text}) == []
    text2 = '''
interface Node { void run(Object x); }
class Leaf implements Node { public void run(Object x) {} }
public class Group implements Node {
    private List<Node> children = new ArrayList<>();
    public void add(Node child) { children.add(child); }
    public void run(Object x) { for (Node one : children) { one.run(x); } }
}'''
    assert found(tmp_path, 'java', {'Group.java': text2}) == []


def test_csharp_list_and_event_are_observer(tmp_path):
    text = '''
using System;
using System.Collections.Generic;
public interface IListener { void Notify(object event); }
public class First : IListener { public void Notify(object e) {} }
public class Second : IListener { public void Notify(object e) {} }
public class Publisher {
    private List<IListener> _listeners = new();
    public void Add(IListener listener) { _listeners.Add(listener); }
    public void Send(object event) { foreach (var one in _listeners) { one.Notify(event); } }
}'''
    assert found(tmp_path, 'cs', {'Pub.cs': text}) == [
        ('Publisher', ['First', 'Publisher', 'Second'], 10)]
    text2 = '''
using System;
public class Publisher {
    public event EventHandler Changed;
    public void Raise() { Changed?.Invoke(this, EventArgs.Empty); }
}
public class Subscriber {
    public void Hook(Publisher publisher) { publisher.Changed += OnChanged; }
    private void OnChanged(object sender, EventArgs e) {}
}'''
    assert found(tmp_path, 'cs', {'Pub.cs': text2}) == [('Publisher', ['Publisher'], 5)]


def test_csharp_event_without_subscriber_is_not_observer(tmp_path):
    text = '''
using System;
public class Publisher {
    public event EventHandler Changed;
    public void Raise() { Changed?.Invoke(this, EventArgs.Empty); }
}'''
    assert found(tmp_path, 'cs', {'Pub.cs': text}) == []


def test_observer_close_of_kept_resources_is_not_notification(tmp_path):
    text = '''
import java.util.*;
public class Session {
    private final List<Cursor> cursors = new ArrayList<>();
    public void register(Cursor cursor) { cursors.add(cursor); }
    public void closeCursors() {
        for (Cursor cursor : cursors) { cursor.close(); }
        cursors.clear();
    }
}
interface Cursor { void close(); }'''
    assert found(tmp_path, 'java', {'Session.java': text}) == []


def test_observer_concrete_class_is_a_child_not_a_subscriber(tmp_path):
    text = '''
import java.util.*;
class Child { public void update(Object event) {} }
public class Parent {
    private List<Child> children = new ArrayList<>();
    public void add(Child child) { children.add(child); }
    public void updateAll(Object event) { for (Child one : children) { one.update(event); } }
}'''
    assert found(tmp_path, 'java', {'Parent.java': text}) == []


def test_observer_abstract_or_function_subscriber_stays(tmp_path):
    text = '''
import java.util.*;
abstract class Child { public abstract void update(Object event); }
class Leaf extends Child { public void update(Object event) {} }
public class Parent {
    private List<Child> children = new ArrayList<>();
    public void add(Child child) { children.add(child); }
    public void updateAll(Object event) { for (Child one : children) { one.update(event); } }
}'''
    assert found(tmp_path, 'java', {'Parent.java': text}) == [
        ('Parent', ['Leaf', 'Parent'], 8)]
    text2 = '''
import java.util.*;
public class Bus {
    private List<Runnable> handlers = new ArrayList<>();
    public void on(Runnable handler) { handlers.add(handler); }
    public void emit() { for (Runnable one : handlers) { one.run(); } }
}'''
    assert found(tmp_path / 'bus', 'java', {'Bus.java': text2}) == [('Bus', ['Bus'], 6)]
