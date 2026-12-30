"""Proves the observer sign on small Rust sources: the shapes it must find and the look-alikes it must pass by."""
from lekalo14_analyzer.trees import scan_tree

HEAD = '''pub trait Listener { fn notify(&self, event: i32); fn weight(&self) -> i32; }
    pub struct First; impl Listener for First { fn notify(&self, event: i32) { } fn weight(&self) -> i32 { 1 } }
    pub struct Second; impl Listener for Second { fn notify(&self, event: i32) { } fn weight(&self) -> i32 { 2 } }
    '''


def seen(tmp_path, text, kind='observer'):
    """The finds of one kind in a small project: (name, line, parts)."""
    (tmp_path / 'a.rs').write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan('rust', str(tmp_path), ['.'])
    assert not bad
    return {(g['name'].split('.')[-1], g['line'], tuple(p.split('.')[-1] for p in g['parts']))
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind}


def test_a_list_of_objects_given_by_a_method_is_observer(tmp_path):
    text = HEAD + '''pub struct Publisher { listeners: Vec<Box<dyn Listener>> }
        impl Publisher {
            pub fn new() -> Self { Publisher { listeners: Vec::new() } }
            pub fn add(&mut self, listener: Box<dyn Listener>) { self.listeners.push(listener); }
            pub fn send(&self, event: i32) { for one in &self.listeners { one.notify(event); } } }'''
    assert seen(tmp_path, text) == {('Publisher', 8, ('First', 'Publisher', 'Second'))}


def test_a_map_of_lists_of_functions_is_observer(tmp_path):
    text = '''use std::collections::HashMap;
        pub type Handler = fn(i32);
        pub struct Events { events: HashMap<String, Vec<Handler>> }
        impl Events {
            pub fn on(&mut self, name: String, handler: Handler) {
                self.events.entry(name).or_default().push(handler); }
            pub fn fire(&self, name: &str, value: i32) {
                let kept = self.events.get(name).unwrap();
                for one in kept { one(value); } } }'''
    assert seen(tmp_path, text) == {('Events', 9, ('Events',))}


def test_a_walk_over_a_copy_of_the_list_is_observer(tmp_path):
    text = HEAD + '''pub struct Publisher { listeners: Vec<Box<dyn Listener>> }
        impl Publisher {
            pub fn add(&mut self, listener: Box<dyn Listener>) { self.listeners.push(listener); }
            pub fn send(&self, event: i32) {
                let all = self.listeners.clone();
                all.iter().for_each(|one| { one.notify(event); }); } }'''
    assert seen(tmp_path, text) == {('Publisher', 9, ('First', 'Publisher', 'Second'))}


def test_the_constructor_giving_the_list_is_no_notice(tmp_path):
    """Only the constructor puts the kept ones in: nobody subscribes later."""
    text = HEAD + '''pub struct Publisher { listeners: Vec<Box<dyn Listener>> }
        impl Publisher {
            pub fn new(listener: Box<dyn Listener>) -> Self {
                Publisher { listeners: vec![listener] } }
            pub fn send(&self, event: i32) { for one in &self.listeners { one.notify(event); } } }'''
    assert not seen(tmp_path, text)


def test_a_list_the_class_fills_itself_is_no_observer(tmp_path):
    text = HEAD + '''pub struct Publisher { listeners: Vec<Box<dyn Listener>> }
        impl Publisher {
            pub fn add(&mut self) { self.listeners.push(Box::new(First)); }
            pub fn send(&self, event: i32) { for one in &self.listeners { one.notify(event); } } }'''
    assert not seen(tmp_path, text)


def test_a_walk_that_gathers_answers_is_no_notice(tmp_path):
    text = HEAD + '''pub struct Publisher { listeners: Vec<Box<dyn Listener>> }
        impl Publisher {
            pub fn add(&mut self, listener: Box<dyn Listener>) { self.listeners.push(listener); }
            pub fn send(&self, event: i32) -> Vec<i32> {
                self.listeners.iter().map(|one| one.notify(event)).collect() } }'''
    assert not seen(tmp_path, text)


def test_a_walk_that_selects_by_the_answers_is_no_notice(tmp_path):
    """The kept ones are asked first, and their answers decide who is called."""
    text = HEAD + '''pub struct Publisher { listeners: Vec<Box<dyn Listener>> }
        impl Publisher {
            pub fn add(&mut self, listener: Box<dyn Listener>) { self.listeners.push(listener); }
            pub fn send(&self, event: i32) {
                self.listeners.iter().filter(|one| one.weight() > 0).for_each(|one| { one.notify(event); }); } }'''
    assert not seen(tmp_path, text)


def test_a_walk_that_stops_at_the_first_one_is_no_notice(tmp_path):
    text = HEAD + '''pub struct Check { listeners: Vec<Box<dyn Listener>> }
        impl Check {
            pub fn add(&mut self, listener: Box<dyn Listener>) { self.listeners.push(listener); }
            pub fn send(&self, event: i32) -> bool {
                for one in &self.listeners { one.notify(event); return true; } false } }'''
    assert not seen(tmp_path, text)


def test_a_group_calling_its_own_parts_is_a_composite(tmp_path):
    """The same method the class writes, given to each of its parts: a group acting as one."""
    text = '''pub trait Listener { fn notify(&self, event: i32); fn add(&mut self, one: Box<dyn Listener>); }
        pub struct Group { parts: Vec<Box<dyn Listener>> }
        impl Listener for Group {
            fn add(&mut self, one: Box<dyn Listener>) { self.parts.push(one); }
            fn notify(&self, event: i32) { for part in &self.parts { part.notify(event); } } }'''
    assert not seen(tmp_path, text)


def test_a_queue_taken_apart_is_no_observer(tmp_path):
    text = HEAD + '''pub struct Queue { jobs: Vec<Box<dyn Listener>> }
        impl Queue {
            pub fn add(&mut self, job: Box<dyn Listener>) { self.jobs.push(job); }
            pub fn run(&mut self) { while let Some(one) = self.jobs.pop() { one.notify(1); } }
            pub fn flush(&mut self) { for one in self.jobs.drain(..) { one.notify(2); } } }'''
    assert not seen(tmp_path, text)


def test_data_read_from_the_kept_ones_is_no_observer(tmp_path):
    text = HEAD + '''pub struct Publisher { listeners: Vec<Box<dyn Listener>> }
        impl Publisher {
            pub fn add(&mut self, listener: Box<dyn Listener>) { self.listeners.push(listener); }
            pub fn send(&self, event: i32) { for one in &self.listeners { one.notify(event); } }
            pub fn total(&self) -> i32 {
                let mut sum = 0;
                for one in &self.listeners { sum += one.weight(); }
                sum } }'''
    assert not seen(tmp_path, text)


def test_an_object_made_for_the_walk_and_used_after_it_is_no_notice(tmp_path):
    text = HEAD + '''pub struct Done { pub value: i32 }
        pub struct Publisher { listeners: Vec<Box<dyn Listener>> }
        impl Publisher {
            pub fn add(&mut self, listener: Box<dyn Listener>) { self.listeners.push(listener); }
            pub fn send(&self, event: i32) -> Done {
                let report = Done { value: event };
                for one in &self.listeners { one.notify(report.value); }
                report } }'''
    assert not seen(tmp_path, text)


def test_a_list_of_plain_data_is_no_observer(tmp_path):
    text = '''pub struct Marks { values: Vec<i32> }
        impl Marks {
            pub fn add(&mut self, value: i32) { self.values.push(value); }
            pub fn each(&self) { for one in &self.values { println!("{}", one); } } }'''
    assert not seen(tmp_path, text)


def test_an_object_from_a_declared_constructor_is_still_built(tmp_path):
    """`let report = Done::of(event)`: the project declares `of` to give `Done` back — the same build, no notice."""
    text = HEAD + '''pub struct Done { pub value: i32 }
        impl Done { pub fn of(value: i32) -> Done { Done { value: value } } }
        pub struct Publisher { listeners: Vec<Box<dyn Listener>> }
        impl Publisher {
            pub fn add(&mut self, listener: Box<dyn Listener>) { self.listeners.push(listener); }
            pub fn send(&self, event: i32) -> Done {
                let report = Done::of(event);
                for one in &self.listeners { one.notify(report.value); }
                report } }'''
    assert not seen(tmp_path, text)
