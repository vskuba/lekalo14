"""Proves the observer sign on small C# sources."""


def test_csharp_list_and_event_are_observer(tmp_path, found):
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
    assert found(tmp_path, {'Pub.cs': text}) == [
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
    assert found(tmp_path, {'Pub.cs': text2}) == [('Publisher', ['Publisher'], 5)]


def test_csharp_event_without_subscriber_is_not_observer(tmp_path, found):
    text = '''
using System;
public class Publisher {
    public event EventHandler Changed;
    public void Raise() { Changed?.Invoke(this, EventArgs.Empty); }
}'''
    assert found(tmp_path, {'Pub.cs': text}) == []
