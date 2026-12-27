"""Proves the lazy load sign on small Rust sources: a field made once and given back, and the caches around it."""
from lekalo14_analyzer.trees import scan_tree

HEAD = '''pub struct Conf { pub name: String }
    impl Conf { pub fn read() -> Conf { Conf { name: "c".into() } } }
    '''


def seen(tmp_path, text, kind='lazy_load'):
    (tmp_path / 'a.rs').write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan('rust', str(tmp_path), ['.'])
    assert not bad
    return {(g['name'].split('.')[-1], g['line']) for one in rows for g in one.get('groups', ()) if g['kind'] == kind}


def test_an_empty_cell_is_filled_once_and_given_back(tmp_path):
    text = HEAD + '''use std::cell::OnceCell;
        pub struct Holder { cell: OnceCell<Conf> }
        impl Holder {
            pub fn value(&mut self) -> &Conf { self.cell.get_or_init(Conf::read) } }'''
    assert seen(tmp_path, text) == {('Holder', 6)}


def test_an_option_checked_and_filled_gives_the_field_back(tmp_path):
    text = HEAD + '''pub struct Holder { held: Option<Conf> }
        impl Holder {
            pub fn value(&mut self) -> Option<&Conf> {
                if self.held.is_none() { self.held = Some(Conf::read()); }
                self.held.as_ref() } }'''
    assert seen(tmp_path, text) == {('Holder', 6)}


def test_a_lazy_field_is_made_at_the_first_read(tmp_path):
    text = HEAD + '''use std::sync::LazyLock;
        pub struct Holder { held: LazyLock<Conf> }
        impl Holder {
            pub fn new() -> Holder { Holder { held: LazyLock::new(Conf::read) } }
            pub fn value(&self) -> &Conf { &self.held } }'''
    assert seen(tmp_path, text) == {('Holder', 6)}


def test_a_map_filled_by_the_callers_key_is_no_lazy_field(tmp_path):
    text = HEAD + '''use std::collections::HashMap;
        pub struct Holder { held: HashMap<String, Conf> }
        impl Holder {
            pub fn value(&mut self, name: &str) -> &Conf {
                self.held.entry(name.to_string()).or_insert_with(Conf::read) } }'''
    assert not seen(tmp_path, text)


def test_a_field_made_once_at_the_start_is_no_lazy_load(tmp_path):
    text = HEAD + '''use std::cell::OnceCell;
        pub struct Holder { cell: OnceCell<Conf> }
        impl Holder {
            pub fn new() -> Holder { let mut h = Holder { cell: OnceCell::new() };
                h.cell.set(Conf::read()).ok(); h }
            pub fn value(&self) -> Option<&Conf> { self.cell.get() } }'''
    assert not seen(tmp_path, text)


def test_a_field_that_is_only_read_and_made_elsewhere_is_no_lazy_load(tmp_path):
    text = HEAD + '''pub struct Holder { held: Option<Conf> }
        impl Holder {
            pub fn set(&mut self, value: Conf) { self.held = Some(value); }
            pub fn value(&self) -> Option<&Conf> { self.held.as_ref() } }'''
    assert not seen(tmp_path, text)


def test_a_method_that_throws_on_an_empty_field_loads_nothing(tmp_path):
    text = HEAD + '''pub struct Holder { held: Option<Conf> }
        impl Holder {
            pub fn value(&self) -> &Conf {
                match &self.held { Some(one) => one, None => panic!("not set") } } }'''
    assert not seen(tmp_path, text)


def test_a_number_counted_once_is_a_memo_not_a_loaded_value(tmp_path):
    text = '''pub struct Holder { count: std::cell::OnceCell<usize> }
        impl Holder {
            fn size() -> usize { 42 }
            pub fn total(&mut self) -> &usize { self.count.get_or_init(Holder::size) } }'''
    assert not seen(tmp_path, text)


def test_a_value_made_in_a_local_cell_is_no_field_of_the_type(tmp_path):
    text = HEAD + '''use std::cell::OnceCell;
        pub struct Holder { cell: OnceCell<Conf> }
        impl Holder {
            pub fn value(&mut self) -> &Conf {
                let mut copy = OnceCell::new();
                copy.get_or_init(Conf::read) } }'''
    assert not seen(tmp_path, text)


def test_a_method_that_still_throws_on_an_empty_field_loads_nothing(tmp_path):
    text = HEAD + '''pub struct Holder { held: Option<Conf> }
        impl Holder {
            pub fn value(&mut self) -> &Conf {
                if self.held.is_none() { self.held = Some(Conf::read()); }
                match &self.held { Some(one) => one, None => panic!("empty") } } }'''
    assert not seen(tmp_path, text)


def test_a_list_refilled_on_a_condition_is_no_lazy_value(tmp_path):
    text = HEAD + '''pub struct Holder { held: Vec<Conf> }
        impl Holder {
            pub fn value(&mut self) -> &Vec<Conf> {
                if self.held.is_empty() { self.held = vec![Conf::read()]; }
                &self.held } }'''
    assert not seen(tmp_path, text)


def test_a_field_filled_on_a_callers_word_is_no_lazy_load(tmp_path):
    text = HEAD + '''pub struct Holder { held: Option<Conf> }
        impl Holder {
            pub fn value(&mut self, asked: bool) -> Option<&Conf> {
                if asked { self.held = Some(Conf::read()); }
                self.held.as_ref() } }'''
    assert not seen(tmp_path, text)


def test_a_value_taken_from_the_caller_makes_nothing(tmp_path):
    text = HEAD + '''use std::cell::OnceCell;
        pub struct Holder { cell: OnceCell<Conf> }
        impl Holder {
            pub fn value(&mut self, given: Conf) -> &Conf { self.cell.get_or_init(|| given) } }'''
    assert not seen(tmp_path, text)


def test_the_field_through_the_wrappers_of_the_language(tmp_path):
    """`Ok(self.file.as_mut().unwrap())`: the answer is the field, seen through `Ok`, `as_mut`, `unwrap`."""
    text = HEAD + '''pub struct Holder { held: Option<Conf> }
        impl Holder {
            pub fn value(&mut self) -> Option<&Conf> {
                if self.held.is_none() { self.held = Some(Conf::read()); }
                Ok(self.held.as_mut().unwrap()) } }'''
    assert seen(tmp_path, text) == {('Holder', 6)}


def test_a_method_that_gives_nothing_back_is_no_lazy_load(tmp_path):
    """`get_or_insert` used to work ON the field: no return type, nothing handed to the caller."""
    text = HEAD + '''use std::cell::OnceCell;
        pub struct Holder { cell: OnceCell<Conf> }
        impl Holder {
            pub fn touch(&mut self) { let held = self.cell.get_or_insert(Conf::read());
                held.name.push_str("!"); }
            pub fn fill(&mut self) { self.cell.get_or_insert(Conf::read()) } }'''
    assert not seen(tmp_path, text)


def test_a_unit_return_type_gives_nothing_back(tmp_path):
    """`-> ()` says the same as no return type at all: the caller is given nothing."""
    text = HEAD + '''use std::cell::OnceCell;
        pub struct Holder { cell: OnceCell<Conf> }
        impl Holder {
            pub fn fill(&mut self) -> () { self.cell.get_or_insert(Conf::read()) } }'''
    assert not seen(tmp_path, text)


def test_a_value_built_from_the_field_is_not_the_field(tmp_path):
    """The answer reads a part of the held value: a getter over a filled cell, not the cell given back."""
    text = HEAD + '''use std::cell::OnceCell;
        pub struct Holder { cell: OnceCell<Conf> }
        impl Holder {
            pub fn name(&mut self) -> String { self.cell.get_or_init(Conf::read).name.clone() } }'''
    assert not seen(tmp_path, text)


def test_a_field_that_may_stay_empty_fills_nothing(tmp_path):
    """`peeked = rx.try_recv().ok()` may leave the field empty: that is a slot of a channel, not a load."""
    text = HEAD + '''pub struct Peek { rx: std::sync::mpsc::Receiver<Conf>, peeked: Option<Conf> }
        impl Peek {
            pub fn peek(&mut self) -> Option<&Conf> {
                if self.peeked.is_none() { self.peeked = self.rx.try_recv().ok(); }
                self.peeked.as_ref() } }'''
    assert not seen(tmp_path, text)


def test_a_field_another_method_takes_away_is_a_buffer(tmp_path):
    """The value is made, kept, given back — and another method takes it out again for its caller."""
    text = HEAD + '''pub struct Holder { held: Option<Conf> }
        impl Holder {
            pub fn value(&mut self) -> Option<&Conf> {
                if self.held.is_none() { self.held = Some(Conf::read()); }
                self.held.as_ref() }
            pub fn drain(&mut self) -> Option<Conf> { self.held.take() } }'''
    assert not seen(tmp_path, text)


def test_a_value_only_made_by_get_or_insert_of_an_option(tmp_path):
    """`get_or_insert_with` on an Option field fills it with a made value and gives the field back."""
    text = HEAD + '''pub struct Holder { held: Option<Conf> }
        impl Holder {
            pub fn value(&mut self) -> &Conf { self.held.get_or_insert_with(Conf::read) } }'''
    assert seen(tmp_path, text) == {('Holder', 5)}
