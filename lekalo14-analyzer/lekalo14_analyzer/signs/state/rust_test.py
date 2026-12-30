"""Proves the state sign on small Rust sources: the shapes it must find and the look-alikes it must pass by."""


def test_rust_state_holds_a_box_and_the_states_go_on(tmp_path, groups):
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
