"""Proves the decorator sign on small Rust sources: the shapes it must find and the look-alikes it must pass by."""
from lekalo14_analyzer.trees import scan_tree

SHOP = 'pub trait Shop { fn sell(&self, a: i32) -> i32; fn other(&self) -> i32; }\n'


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


def test_rust_decorator_wraps_box_dyn_and_generic(tmp_path):
    assert groups(tmp_path, SHOP + '''pub struct Wrap { inner: Box<dyn Shop> }
        impl Shop for Wrap { fn sell(&self, a: i32) -> i32 { self.inner.sell(a) + 1 } fn other(&self) -> i32 { 0 } }''') == {
        ('decorator', 'Shop', 1)}
    assert groups(tmp_path, SHOP + '''pub struct GenericWrap<T: Shop> { inner: T }
        impl<T: Shop> Shop for GenericWrap<T> { fn sell(&self, a: i32) -> i32 { self.inner.sell(a) } fn other(&self) -> i32 { 0 } }''') == {
        ('decorator', 'Shop', 1)}
    # look-alikes: a box of another trait, and a bound that is not the trait of the impl
    assert not groups(tmp_path, SHOP + '''pub trait Other { fn sell(&self, a: i32) -> i32; }
        pub struct Wrap { inner: Box<dyn Other> }
        impl Shop for Wrap { fn sell(&self, a: i32) -> i32 { self.inner.sell(a) } fn other(&self) -> i32 { 0 } }''')
    assert not groups(tmp_path, SHOP + '''pub struct GenericWrap<T: Clone> { inner: T }
        impl<T: Shop> Shop for GenericWrap<T> { fn sell(&self, a: i32) -> i32 { self.inner.sell(a) } fn other(&self) -> i32 { 0 } }''')
    # a concrete field that does not implement the trait is not a wrapper of it
    assert not groups(tmp_path, SHOP + '''pub struct Far; impl Far { pub fn sell(&self, a: i32) -> i32 { 0 } }
        pub struct Wrap { inner: Far }
        impl Shop for Wrap { fn sell(&self, a: i32) -> i32 { self.inner.sell(a) } fn other(&self) -> i32 { 0 } }''')


def test_rust_one_wrapper_is_one_pattern(tmp_path):
    """One method always passes the call on, the other only on a condition: one decorator, not two patterns."""
    assert groups(tmp_path, SHOP + '''pub struct Wrap { inner: Box<dyn Shop>, open: bool }
        impl Shop for Wrap { fn sell(&self, a: i32) -> i32 { if self.open { self.inner.sell(a) } else { 0 } }
            fn other(&self) -> i32 { self.inner.other() } }''') == {('decorator', 'Shop', 1)}


def test_rust_two_sides_and_everyday_traits_are_no_wrappers(tmp_path):
    """A pair with two sides, and printing passed to a field."""
    assert not groups(tmp_path, SHOP + '''pub struct Pair { left: Box<dyn Shop>, right: Box<dyn Shop> }
        impl Shop for Pair { fn sell(&self, a: i32) -> i32 { self.left.sell(a) } fn other(&self) -> i32 { self.right.other() } }''')
    assert not groups(tmp_path, '''use std::fmt; pub struct Kind; pub struct Fault { kind: Kind, parts: Vec<Kind> }
        impl fmt::Display for Kind { fn fmt(&self, f: &mut fmt::Formatter) -> fmt::Result { f.write_str("k") } }
        impl fmt::Display for Fault { fn fmt(&self, f: &mut fmt::Formatter) -> fmt::Result {
            for part in &self.parts { part.fmt(f)?; } self.kind.fmt(f) } }''')
