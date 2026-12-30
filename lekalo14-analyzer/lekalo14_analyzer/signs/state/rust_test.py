"""Proves the state sign on small Rust sources: the shapes it must find and the look-alikes it must pass by."""
from lekalo14_analyzer.trees import scan_tree


def scanned(tmp_path, files):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan('rust', str(tmp_path), ['.'])
    return {one['name']: one for one in rows}, bad


def groups(tmp_path, text):
    at, bad = scanned(tmp_path, {'a.rs': text})
    assert not bad
    return {(g['kind'], g['name'].split('.')[-1], len(g['parts'])) for one in at.values() for g in one.get('groups', ())}


def test_rust_state_holds_a_box_and_the_states_go_on(tmp_path):
    head = '''pub trait State { fn next(&mut self) -> Box<dyn State>; }
        pub struct Locked; impl State for Locked { fn next(&mut self) -> Box<dyn State> { Box::new(Unlocked) } }
        pub struct Unlocked; impl State for Unlocked { fn next(&mut self) -> Box<dyn State> { Box::new(Locked) } }
        pub struct Audited; impl State for Audited { fn next(&mut self) -> Box<dyn State> { Box::new(Locked) } }
        '''
    assert groups(tmp_path, head + '''pub struct Machine { state: Box<dyn State> }''') == {('state', 'State', 3)}
    # look-alikes: only two states, and states that never return the next one
    assert not groups(tmp_path, '''pub trait State { fn next(&mut self) -> Box<dyn State>; }
        pub struct Locked; impl State for Locked { fn next(&mut self) -> Box<dyn State> { Box::new(Unlocked) } }
        pub struct Unlocked; impl State for Unlocked { fn next(&mut self) -> Box<dyn State> { Box::new(Locked) } }
        pub struct Machine { state: Box<dyn State> }''')
    assert not groups(tmp_path, '''pub trait State { fn next(&mut self); }
        pub struct Locked; impl State for Locked { fn next(&mut self) { } }
        pub struct Unlocked; impl State for Unlocked { fn next(&mut self) { } }
        pub struct Audited; impl State for Audited { fn next(&mut self) { } }
        pub struct Machine { state: Box<dyn State> }''')
