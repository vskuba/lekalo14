"""Proves the registry sign on small Rust sources: the maps it must find and the look-alikes it must pass by."""
from lekalo14_analyzer.trees import scan_tree

HEAD = '''use std::collections::HashMap;
    pub trait Handler { fn run(&self, value: i32) -> i32; }
    pub struct Upper; impl Handler for Upper { fn run(&self, value: i32) -> i32 { value } }
    '''


def seen(tmp_path, text, kind='registry'):
    (tmp_path / 'a.rs').write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan('rust', str(tmp_path), ['.'])
    assert not bad
    return {(g['name'].split('.')[-1], g['line']) for one in rows for g in one.get('groups', ()) if g['kind'] == kind}


def test_a_map_of_objects_under_text_keys_is_registry(tmp_path):
    text = HEAD + '''pub struct Kinds { map: HashMap<String, Box<dyn Handler>> }
        impl Kinds {
            pub fn add(&mut self, name: String, handler: Box<dyn Handler>) {
                self.map.insert(name, handler); }
            pub fn find(&self, name: &str) -> Option<&Box<dyn Handler>> { self.map.get(name) } }'''
    assert seen(tmp_path, text) == {('Kinds', 8)}


def test_a_name_read_from_the_kept_object_is_registry(tmp_path):
    text = '''pub struct Def { pub title: String }
        impl Def { pub fn title(&self) -> String { self.title.clone() } }
        use std::collections::HashMap;
        pub struct Kinds { map: HashMap<String, Def> }
        impl Kinds {
            pub fn add(&mut self, def: Def) { self.map.insert(def.title(), def); }
            pub fn find(&self, name: &str) -> Option<&Def> { self.map.get(name) } }'''
    assert seen(tmp_path, text) == {('Kinds', 7)}


def test_a_map_of_functions_given_back_cloned_is_registry(tmp_path):
    text = '''use std::collections::BTreeMap;
    use std::rc::Rc;
    pub struct Table { steps: BTreeMap<String, Rc<dyn Fn(i32) -> i32>> }
    impl Table {
        pub fn put(&mut self, name: String, step: Rc<dyn Fn(i32) -> i32>) {
            self.steps.insert(name, step); }
        pub fn take(&self, name: &str) -> Option<Rc<dyn Fn(i32) -> i32>> {
            self.steps.get(name).cloned() } }'''
    assert seen(tmp_path, text) == {('Table', 8)}


def test_numbers_as_keys_are_no_names(tmp_path):
    text = HEAD + '''pub struct Kinds { map: HashMap<i32, Box<dyn Handler>> }
        impl Kinds {
            pub fn add(&mut self, id: i32, handler: Box<dyn Handler>) { self.map.insert(id, handler); }
            pub fn find(&self, id: i32) -> Option<&Box<dyn Handler>> { self.map.get(&id) } }'''
    assert not seen(tmp_path, text)


def test_plain_data_kept_is_no_registry(tmp_path):
    text = '''use std::collections::HashMap;
        pub struct Kinds { map: HashMap<String, i32> }
        impl Kinds {
            pub fn add(&mut self, name: String, value: i32) { self.map.insert(name, value); }
            pub fn find(&self, name: &str) -> Option<&i32> { self.map.get(name) } }'''
    assert not seen(tmp_path, text)


def test_a_value_that_only_holds_data_is_no_registry(tmp_path):
    """The kept thing is a pair of plain values with two makers aside, not an object of its own."""
    text = '''use std::collections::HashMap;
        pub enum Slot { One(String), Two(i32) }
        impl Slot { pub fn one(text: String) -> Slot { Slot::One(text) } }
        pub struct Kinds { map: HashMap<String, Slot> }
        impl Kinds {
            pub fn add(&mut self, name: String, slot: Slot) { self.map.insert(name, slot); }
            pub fn find(&self, name: &str) -> Option<&Slot> { self.map.get(name) } }'''
    assert not seen(tmp_path, text)


def test_a_value_taken_from_another_object_is_no_put(tmp_path):
    """The map is filled from the outside: no method puts ITS OWN parameter in."""
    text = HEAD + '''pub struct Kinds { map: HashMap<String, Box<dyn Handler>>, other: Vec<Box<dyn Handler>> }
        impl Kinds {
            pub fn move_in(&mut self, name: String) {
                let one = self.other.pop().unwrap();
                self.map.insert(name, one); }
            pub fn find(&self, name: &str) -> Option<&Box<dyn Handler>> { self.map.get(name) } }'''
    assert not seen(tmp_path, text)


def test_a_getter_by_a_fixed_name_is_no_registry(tmp_path):
    text = HEAD + '''pub struct Kinds { map: HashMap<String, Box<dyn Handler>> }
        impl Kinds {
            pub fn add(&mut self, name: String, handler: Box<dyn Handler>) { self.map.insert(name, handler); }
            pub fn find(&self) -> Option<&Box<dyn Handler>> { self.map.get("upper") } }'''
    assert not seen(tmp_path, text)


def test_a_getter_that_makes_the_missing_entry_is_no_registry(tmp_path):
    """The getter fills the map itself when the name is not there yet: a cache."""
    text = HEAD + '''pub struct Kinds { map: HashMap<String, Box<dyn Handler>> }
        impl Kinds {
            pub fn add(&mut self, name: String, handler: Box<dyn Handler>) { self.map.insert(name, handler); }
            pub fn find(&mut self, name: &str) -> &Box<dyn Handler> {
                if !self.map.contains_key(name) { self.map.insert(name.to_string(), Box::new(Upper)); }
                self.map.get(name).unwrap() } }'''
    assert not seen(tmp_path, text)


def test_a_getter_that_asks_another_method_to_fill_is_no_registry(tmp_path):
    text = HEAD + '''pub struct Kinds { map: HashMap<String, Box<dyn Handler>> }
        impl Kinds {
            pub fn add(&mut self, name: String, handler: Box<dyn Handler>) { self.map.insert(name, handler); }
            pub fn load(&mut self, name: &str) { let one: Box<dyn Handler> = Box::new(Upper);
                self.map.insert(name.to_string(), one); }
            pub fn find(&mut self, name: &str) -> Option<&Box<dyn Handler>> {
                if !self.map.contains_key(name) { self.load(name); }
                self.map.get(name) } }'''
    assert not seen(tmp_path, text)


def test_a_map_filled_only_where_the_type_is_made_is_no_registry(tmp_path):
    text = HEAD + '''pub struct Kinds { map: HashMap<String, Box<dyn Handler>> }
        impl Kinds {
            pub fn new(handler: Box<dyn Handler>) -> Kinds {
                let mut map = HashMap::new(); map.insert("upper".to_string(), handler);
                Kinds { map } }
            pub fn find(&self, name: &str) -> Option<&Box<dyn Handler>> { self.map.get(name) } }'''
    assert not seen(tmp_path, text)
