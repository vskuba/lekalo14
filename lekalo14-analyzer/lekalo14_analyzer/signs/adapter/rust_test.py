"""Proves the adapter sign on small Rust sources: one library object behind a trait of the project, and its look-alikes."""
from lekalo14_analyzer.trees import scan_tree

LIB = '''pub mod far { pub struct Far; impl Far { pub fn read(&self, key: &str) -> String { key.into() }
    pub fn reset(&mut self) -> i32 { 0 } pub fn name(&self) -> String { "f".into() } } }
    pub trait Source { fn take(&mut self, key: &str) -> String; fn reset(&mut self) -> i32;
        fn name(&mut self) -> String; }
    '''


def seen(tmp_path, text, kind='adapter'):
    (tmp_path / 'a.rs').write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan('rust', str(tmp_path), ['.'])
    assert not bad
    return {(g['name'].split('.')[-1], g['line'], tuple(p.split('.')[-1] for p in g['parts']))
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind}


def test_a_library_object_behind_the_contract_is_adapter(tmp_path):
    """The class answers for a trait of this project and gives every call to one object of a library."""
    text = '''extern crate far_lib;
        use far_lib::Far;
        pub trait Source { fn take(&mut self, key: &str) -> String; fn reset(&mut self) -> i32; }
        pub struct Bridge { inner: Far }
        impl Source for Bridge {
            fn take(&mut self, key: &str) -> String { self.inner.read(key) }
            fn reset(&mut self) -> i32 { self.inner.reset() } }'''
    assert seen(tmp_path, text) == {('Source', 6, ('Bridge',))}


def test_half_of_the_contract_is_enough(tmp_path):
    text = '''extern crate far_lib;
        use far_lib::Far;
        pub trait Source { fn take(&mut self, key: &str) -> String; fn reset(&mut self) -> i32;
            fn name(&mut self) -> String; }
        pub struct Bridge { inner: Far, note: String }
        impl Source for Bridge {
            fn take(&mut self, key: &str) -> String { let answer = self.inner.read(key); answer }
            fn reset(&mut self) -> i32 { self.inner.reset() }
            fn name(&mut self) -> String { "none".into() } }'''
    assert seen(tmp_path, text) == {('Source', 7, ('Bridge',))}


def test_a_object_of_this_project_is_no_library(tmp_path):
    """The kept thing is a type of the same project: the class delegates, it adapts no foreign interface."""
    text = LIB.replace('pub mod far {', 'pub mod near {') + '''pub struct Bridge { inner: near::Far }
        impl Source for Bridge {
            fn take(&mut self, key: &str) -> String { self.inner.read(key) }
            fn reset(&mut self) -> i32 { self.inner.reset() }
            fn name(&mut self) -> String { self.inner.name() } }'''
    assert not seen(tmp_path, text)


def test_two_library_objects_are_not_one_adapter(tmp_path):
    text = '''extern crate far_lib;
        use far_lib::Far;
        pub trait Source { fn take(&mut self, key: &str) -> String; fn reset(&mut self) -> i32; }
        pub struct Bridge { inner: Far, other: Far }
        impl Source for Bridge {
            fn take(&mut self, key: &str) -> String { self.inner.read(key) }
            fn reset(&mut self) -> i32 { self.other.reset() } }'''
    struct = text.replace('inner: Far, other: Far', 'inner: Far, other: far_lib::Far')
    assert not seen(tmp_path, text) and not seen(tmp_path, struct)


def test_data_and_streams_are_not_the_adapted_object(tmp_path):
    """The calls do go to the one field it keeps — but a file is a stream, not an adapted interface."""
    text = '''use std::fs::File;
        pub trait Source { fn take(&mut self, key: &str) -> String; fn reset(&mut self) -> i32; }
        pub struct Bridge { file: File }
        impl Source for Bridge {
            fn take(&mut self, key: &str) -> String { self.file.read(key) }
            fn reset(&mut self) -> i32 { self.file.set_len(0) } }'''
    assert not seen(tmp_path, text)


def test_a_contract_of_a_library_is_no_contract_of_the_project(tmp_path):
    """Answering a foreign trait is what the library asks, not what this project names."""
    text = '''extern crate far_lib;
        use far_lib::{Far, Source};
        pub struct Bridge { inner: Far }
        impl Source for Bridge {
            fn take(&mut self, key: &str) -> String { self.inner.read(key) }
            fn reset(&mut self) -> i32 { self.inner.reset() } }'''
    assert not seen(tmp_path, text)


def test_an_answer_left_on_the_side_is_no_hand_over(tmp_path):
    text = '''extern crate far_lib;
        use far_lib::Far;
        pub trait Source { fn take(&mut self, key: &str) -> String; }
        pub struct Bridge { inner: Far }
        impl Source for Bridge { fn take(&mut self, key: &str) -> String { self.inner.read(key); "x".into() } }'''
    assert not seen(tmp_path, text)


def test_less_than_half_of_the_contract_hands_over(tmp_path):
    text = '''extern crate far_lib;
        use far_lib::Far;
        pub trait Source { fn take(&mut self, key: &str) -> String; fn reset(&mut self) -> i32;
            fn name(&mut self) -> String; }
        pub struct Bridge { inner: Far }
        impl Source for Bridge {
            fn take(&mut self, key: &str) -> String { self.inner.read(key) }
            fn reset(&mut self) -> i32 { 1 }
            fn name(&mut self) -> String { "x".into() } }'''
    assert not seen(tmp_path, text)


def test_an_answer_worked_on_further_is_no_hand_over(tmp_path):
    text = '''extern crate far_lib;
        use far_lib::Far;
        pub trait Source { fn take(&mut self, key: &str) -> i32; }
        pub struct Bridge { inner: Far }
        impl Source for Bridge { fn take(&mut self, key: &str) -> i32 { self.inner.read(key).len() as i32 } }'''
    assert not seen(tmp_path, text)


def test_the_parameters_never_reach_the_object(tmp_path):
    text = '''extern crate far_lib;
        use far_lib::Far;
        pub trait Source { fn take(&mut self, key: &str) -> String; }
        pub struct Bridge { inner: Far }
        impl Source for Bridge { fn take(&mut self, key: &str) -> String { self.inner.read("fixed") } }'''
    assert not seen(tmp_path, text)


def test_a_trait_of_the_language_is_no_contract(tmp_path):
    text = '''extern crate far_lib;
        use far_lib::Far;
        use std::fmt;
        pub struct Bridge { inner: Far }
        impl fmt::Display for Bridge { fn fmt(&self, f: &mut fmt::Formatter) -> fmt::Result {
            write!(f, "{}", "x") } }'''
    assert not seen(tmp_path, text)


def test_a_generic_name_is_no_library_object(tmp_path):
    """`T` of a type parameter: the class wraps what it is given, it does not adapt a library."""
    text = '''use far_lib::*;
        pub trait Source { fn take(&mut self, key: &str) -> String; }
        pub struct Bridge<T: Source> { inner: T }
        impl<T: Source> Source for Bridge<T> { fn take(&mut self, key: &str) -> String { self.inner.take(key) } }'''
    assert not seen(tmp_path, text)


def test_an_associated_type_of_a_parameter_is_no_library(tmp_path):
    """`item: U::Output` names no class of a library: a type parameter stands for anything."""
    text = '''pub trait Source { fn take(&mut self, key: &str) -> String; }
        pub struct Bridge<U> { inner: U, item: U }
        impl<U: Source> Source for Bridge<U> { fn take(&mut self, key: &str) -> String { self.inner.take(key) } }'''
    assert not seen(tmp_path, text)


def test_a_parameter_mentioned_in_a_closure_is_no_hand_over(tmp_path):
    """The key only appears inside a closure the class runs itself: the object is asked, not handed to."""
    text = '''extern crate far_lib;
        use far_lib::Far;
        pub trait Source { fn take(&mut self, key: &str) -> i32; }
        pub struct Bridge { inner: Far }
        impl Source for Bridge { fn take(&mut self, key: &str) -> i32 {
            self.inner.scan(|name| name == key) } }'''
    assert not seen(tmp_path, text)


def test_a_foreign_object_kept_in_brackets(tmp_path):
    """`struct Bridge(Far);` — a tuple struct keeps its one library object by place."""
    text = '''extern crate far_lib;
        use far_lib::Far;
        pub trait Source { fn take(&mut self, key: &str) -> String; fn reset(&mut self) -> i32; }
        pub struct Bridge(Far);
        impl Source for Bridge {
            fn take(&mut self, key: &str) -> String { self.0.read(key) }
            fn reset(&mut self) -> i32 { self.0.reset() } }'''
    assert seen(tmp_path, text) == {('Source', 6, ('Bridge',))}
