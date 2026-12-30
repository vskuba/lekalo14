"""Proves the state sign on small C# sources."""


def test_csharp_a_context_whose_state_changes_is_state(tmp_path, groups):
    states = '''interface IState { void Handle(Context c); }
        class Open : IState { public void Handle(Context c) { c.SetState(new Closed()); } }
        class Closed : IState { public void Handle(Context c) { c.SetState(new Locked()); } }
        class Locked : IState { public void Handle(Context c) { c.SetState(new Open()); } }
        class Context { private IState _state; public void SetState(IState s) { _state = s; } public void Handle() { _state.Handle(this); } }'''
    assert groups(tmp_path, states) == {('state', 'IState', 3)}
    assert not groups(tmp_path, states.replace(' c.SetState(new Closed());', '').replace(' c.SetState(new Locked());', '').replace(' c.SetState(new Open());', ''))
    assert not groups(tmp_path, '''interface IState { void Handle(Context c); }
        class Open : IState { public void Handle(Context c) { c.SetState(new Open()); } }
        class Closed : IState { public void Handle(Context c) { c.SetState(new Closed()); } }
        class Locked : IState { public void Handle(Context c) { c.SetState(new Locked()); } }
        class Context { private IState _state; public void SetState(IState s) { _state = s; } public void Handle() { _state.Handle(this); } }''')


def test_csharp_a_choice_in_one_method_is_not_state_but_two_methods_are(tmp_path, groups):
    head = '''interface IState { void Handle(Context c); }
        class Open : IState { public void Handle(Context c) {} }
        class Closed : IState { public void Handle(Context c) {} }
        class Locked : IState { public void Handle(Context c) {} }'''
    assert not groups(tmp_path, head + '''
        class Context { private IState _state; public void Choose(bool env) {
            if (env) { _state = new Open(); } else { _state = new Locked(); } }
            public void Handle() { _state.Handle(this); } }''')
    assert groups(tmp_path, head + '''
        class Context { private IState _state;
            public void OpenDoor() { _state = new Open(); }
            public void LockDoor() { _state = new Locked(); }
            public void Handle() { _state.Handle(this); } }''') == {('state', 'IState', 3)}
