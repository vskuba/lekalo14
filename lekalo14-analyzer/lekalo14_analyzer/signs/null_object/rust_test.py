"""Proves the null object sign on small Rust sources: an empty answer for a contract somebody else works at."""
from lekalo14_analyzer.trees import scan_tree

TRAIT = '''pub trait Sink { fn write(&mut self, text: &str) -> i32; fn rest(&mut self) -> Vec<String>;
    fn quiet(&mut self) -> bool; }
    pub struct Loud; impl Sink for Loud { fn write(&mut self, text: &str) -> i32 { text.len() as i32 }
        fn rest(&mut self) -> Vec<String> { vec![String::from("x")] } fn quiet(&mut self) -> bool { false } }
    '''


def seen(tmp_path, text, kind='null_object', name='a.rs'):
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan('rust', str(tmp_path), ['.'])
    assert not bad
    return {(g['name'].split('.')[-1], tuple(p.split('.')[-1] for p in g['parts']))
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind}


def test_the_empty_answer_of_a_worked_contract(tmp_path):
    text = TRAIT + '''pub struct Mute; impl Sink for Mute { fn write(&mut self, text: &str) -> i32 { 0 }
        fn rest(&mut self) -> Vec<String> { Vec::new() } fn quiet(&mut self) -> bool { false } }'''
    assert seen(tmp_path, text) == {('Sink', ('Mute', 'Sink'))}


def test_an_empty_body_and_none_answer(tmp_path):
    text = TRAIT + '''pub struct Mute; impl Sink for Mute { fn write(&mut self, text: &str) -> i32 { 0 }
        fn rest(&mut self) -> Vec<String> { vec![] } fn quiet(&mut self) -> bool { false } }'''
    assert seen(tmp_path, text) == {('Sink', ('Mute', 'Sink'))}


def test_a_contract_that_demands_nothing_has_no_null_answer(tmp_path):
    """Every method of the trait is ready in itself: nothing is demanded, so nothing is answered with nothing."""
    text = '''pub trait Sink { fn rest(&mut self) -> i32 { 7 } }
        pub struct Loud; impl Sink for Loud { fn rest(&mut self) -> i32 { println!("r"); 9 } }
        pub struct Mute; impl Sink for Mute { fn rest(&mut self) -> i32 { 0 } }'''
    assert not seen(tmp_path, text)


def test_giving_back_the_argument_is_work(tmp_path):
    text = TRAIT + '''pub struct Mute; impl Sink for Mute { fn write(&mut self, text: &str) -> i32 { text.len() as i32 }
        fn rest(&mut self) -> Vec<String> { Vec::new() } fn quiet(&mut self) -> bool { false } }'''
    assert not seen(tmp_path, text)


def test_a_parent_that_works_on_its_own_leaves_no_room(tmp_path):
    """The ready method of the contract computes by itself: the class only switches one step off."""
    text = '''pub trait Sink { fn write(&mut self, text: &str) -> i32; fn total(&mut self) -> i32 { 7 } }
        pub struct Loud; impl Sink for Loud { fn write(&mut self, text: &str) -> i32 { text.len() as i32 } }
        pub struct Mute; impl Sink for Mute { fn write(&mut self, text: &str) -> i32 { 0 } }'''
    assert not seen(tmp_path, text)


def test_a_contract_of_only_empty_siblings_is_no_pattern(tmp_path):
    """Nobody works at this contract: two empty types are two stubs, not a null object and its use."""
    text = '''pub trait Sink { fn write(&mut self, text: &str) -> i32; fn rest(&mut self) -> Vec<String>; }
        pub struct Mute; impl Sink for Mute { fn write(&mut self, text: &str) -> i32 { 0 }
            fn rest(&mut self) -> Vec<String> { Vec::new() } }
        pub struct Deaf; impl Sink for Deaf { fn write(&mut self, text: &str) -> i32 { 0 }
            fn rest(&mut self) -> Vec<String> { Vec::new() } }'''
    assert not seen(tmp_path, text)


def test_a_stub_that_leaves_a_demanded_method_out(tmp_path):
    text = TRAIT + '''pub struct Mute; impl Sink for Mute { fn write(&mut self, text: &str) -> i32 { 0 } }'''
    assert not seen(tmp_path, text)


def test_a_method_that_throws_is_not_an_empty_answer(tmp_path):
    text = TRAIT + '''pub struct Mute; impl Sink for Mute { fn write(&mut self, text: &str) -> i32 { 0 }
        fn rest(&mut self) -> Vec<String> { unimplemented!() } fn quiet(&mut self) -> bool { false } }'''
    assert not seen(tmp_path, text)


def test_a_stub_inside_a_test_module_is_no_null_object(tmp_path):
    """The reader of the language passes a `#[cfg(test)] mod` by: no record of it reaches any sign."""
    text = TRAIT + '''#[cfg(test)]
        mod tests { use super::Sink;
            pub struct Mute; impl Sink for Mute { fn write(&mut self, text: &str) -> i32 { 0 }
                fn rest(&mut self) -> Vec<String> { Vec::new() } fn quiet(&mut self) -> bool { false } } }'''
    assert not seen(tmp_path, text)


def test_a_trait_of_the_language_is_no_contract(tmp_path):
    """`Default`, written empty or not, is a trait every type may have: no contract, no null object."""
    text = '''pub struct Loud { pub n: i32 }
        pub trait Default { fn give(&mut self) -> i32; }
        impl Default for Loud { fn give(&mut self) -> i32 { self.n } }
        pub struct Mute; impl Default for Mute { fn give(&mut self) -> i32 { 0 } }'''
    assert not seen(tmp_path, text)


def test_only_empty_hooks_of_a_sibling_are_no_null_object(tmp_path):
    """The bodies are all empty: nobody hands a neutral value back, so the type is a stub, not a null object."""
    text = '''pub trait Sink { fn write(&mut self, text: &str) -> i32; fn rest(&mut self) -> i32; }
        pub struct Loud; impl Sink for Loud { fn write(&mut self, text: &str) -> i32 { println!("l"); 0 }
            fn rest(&mut self) -> i32 { 1 } }
        pub struct Mute; impl Sink for Mute { fn write(&mut self, text: &str) -> i32 { } fn rest(&mut self) -> i32 { } }'''
    assert not seen(tmp_path, text)


def test_code_marked_out_for_tests_is_no_null_object(tmp_path):
    """An impl the compiler only builds for a test is a stub: `#[cfg(test)]` is a fact of the file."""
    stub = TRAIT + '''pub struct Mute;
        #[cfg(test)]
        impl Sink for Mute { fn write(&mut self, text: &str) -> i32 { 0 }
            fn rest(&mut self) -> Vec<String> { Vec::new() } fn quiet(&mut self) -> bool { false } }'''
    assert not seen(tmp_path / 'job', stub)


def test_the_object_handing_itself_over_is_not_an_empty_answer(tmp_path):
    """`fn me(&mut self) -> &Self { self }` is an answer of its own, not the nothing of the pattern."""
    text = '''pub trait Sink { fn me(&mut self) -> &Self; fn rest(&mut self) -> Vec<String>; }
        pub struct Loud { pub n: i32 }
        impl Sink for Loud { fn me(&mut self) -> &Self { let one = self; println!("l"); one }
            fn rest(&mut self) -> Vec<String> { vec![String::from("x")] } }
        pub struct Mute;
        impl Sink for Mute { fn me(&mut self) -> &Self { self }
            fn rest(&mut self) -> Vec<String> { Vec::new() } }'''
    assert not seen(tmp_path, text)


def test_an_answer_of_the_object_itself_is_no_empty_answer(tmp_path):
    """`fn into_thing(self) -> Thing { self }`: the object is passed on, it answers nothing with nothing."""
    text = '''pub struct Thing;
        pub trait Make { fn make(&mut self, name: &str) -> i32; fn into_thing(self) -> Thing; }
        pub struct Other { pub n: i32 }
        impl Make for Other { fn make(&mut self, name: &str) -> i32 { name.len() as i32 }
            fn into_thing(self) -> Thing { Thing } }
        impl Make for Thing { fn make(&mut self, name: &str) -> i32 { 0 }
            fn into_thing(self) -> Thing { self } }'''
    assert not seen(tmp_path, text)


def test_an_empty_body_beside_a_neutral_answer_is_null(tmp_path):
    """One method is a bare `{}`, the other hands a neutral value back: together they answer with nothing."""
    text = TRAIT + '''pub struct Mute; impl Sink for Mute { fn write(&mut self, text: &str) -> i32 { 0 }
        fn rest(&mut self) -> Vec<String> { } fn quiet(&mut self) -> bool { false } }'''
    assert seen(tmp_path, text) == {('Sink', ('Mute', 'Sink'))}


def test_a_type_with_data_of_its_own_answers_rather_than_stands_in(tmp_path):
    """The class carries the query inside and answers `None` about it: an ordinary node, not a null object."""
    text = '''pub struct Query { pub sql: String }
        pub trait Counted { fn rows(&mut self) -> Option<usize>; fn name(&mut self) -> String; }
        pub struct Real { pub q: Query }
        impl Counted for Real { fn rows(&mut self) -> Option<usize> { Some(self.q.sql.len()) }
            fn name(&mut self) -> String { self.q.sql.clone() } }
        pub struct Held { pub query: Query }
        impl Counted for Held { fn rows(&mut self) -> Option<usize> { None }
            fn name(&mut self) -> String { String::new() } }'''
    assert not seen(tmp_path, text)


def test_a_stand_in_holds_nothing(tmp_path):
    """A unit type answers the contract with nothing where a real one writes: the null object."""
    text = '''pub trait Counted { fn rows(&mut self) -> Option<usize>; fn name(&mut self) -> String; }
        pub struct Real { pub n: i32 }
        impl Counted for Real { fn rows(&mut self) -> Option<usize> { Some(self.n as usize) }
            fn name(&mut self) -> String { "real".into() } }
        pub struct None_;
        impl Counted for None_ { fn rows(&mut self) -> Option<usize> { None }
            fn name(&mut self) -> String { String::new() } }'''
    assert seen(tmp_path, text) == {('Counted', ('Counted', 'None_'))}
