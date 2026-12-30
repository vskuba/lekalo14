"""Proves the state sign on small Java sources."""
from lekalo14_analyzer.trees import scan_tree


def groups(tmp_path, lang, text):
    (tmp_path / ('a' + scan_tree.LANGUAGES[lang].ending)).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return {(g['kind'], g['name'].split('.')[-1], len(g['parts'])) for one in rows for g in one.get('groups', ())}

def test_java_a_context_whose_state_changes_is_state(tmp_path):
    states = '''interface State { void handle(Context c); }
        class Open implements State { public void handle(Context c) { c.setState(new Closed()); } }
        class Closed implements State { public void handle(Context c) { c.setState(new Locked()); } }
        class Locked implements State { public void handle(Context c) { c.setState(new Open()); } }
        class Context { private State state; void setState(State s) { this.state = s; } void handle() { state.handle(this); } }'''
    assert groups(tmp_path, 'java', states) == {('state', 'State', 3)}
    assert not groups(tmp_path, 'java', states.replace(' c.setState(new Closed());', '').replace(' c.setState(new Locked());', '').replace(' c.setState(new Open());', ''))
    assert not groups(tmp_path, 'java', '''interface State { void handle(Context c); }
        class Open implements State { public void handle(Context c) { c.setState(new Open()); } }
        class Closed implements State { public void handle(Context c) { c.setState(new Closed()); } }
        class Locked implements State { public void handle(Context c) { c.setState(new Locked()); } }
        class Context { private State state; void setState(State s) { this.state = s; } void handle() { state.handle(this); } }''')


def test_java_a_choice_in_one_method_is_not_state_but_two_methods_are(tmp_path):
    head = '''interface State { void handle(Context c); }
        class Open implements State { public void handle(Context c) {} }
        class Closed implements State { public void handle(Context c) {} }
        class Locked implements State { public void handle(Context c) {} }'''
    assert not groups(tmp_path, 'java', head + '''
        class Context { private State state; void choose(boolean env) {
            if (env) { state = new Open(); } else { state = new Locked(); } }
            void handle() { state.handle(this); } }''')
    assert groups(tmp_path, 'java', head + '''
        class Context { private State state;
            void openDoor() { state = new Open(); }
            void lockDoor() { state = new Locked(); }
            void handle() { state.handle(this); } }''') == {('state', 'State', 3)}
