"""Proves the composite sign on small Rust sources: the shapes it must find and the look-alikes it must pass by."""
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


def test_rust_composite_calls_the_same_method_on_each(tmp_path):
    # `Far` answers the trait with nothing everywhere: beside the composite it is the null object of `Shop`
    head = SHOP + '''pub struct Far; impl Shop for Far { fn sell(&self, a: i32) -> i32 { 0 } fn other(&self) -> i32 { 0 } }
        '''
    assert groups(tmp_path, head + '''pub struct Many { parts: Vec<Box<dyn Shop>> }
        impl Shop for Many { fn sell(&self, a: i32) -> i32 { for p in &self.parts { p.sell(a); } 0 }
            fn other(&self) -> i32 { 0 } }''') == {('composite', 'Shop', 1), ('null_object', 'Shop', 2)}
    assert groups(tmp_path, head + '''pub struct Many { parts: Vec<Box<dyn Shop>> }
        impl Shop for Many { fn sell(&self, a: i32) -> i32 { self.parts.iter().for_each(|p| { p.sell(a); }); 0 }
            fn other(&self) -> i32 { 0 } }''') == {('composite', 'Shop', 1), ('null_object', 'Shop', 2)}
    # look-alikes: a different method on each, and a lone holder with no other type of the trait
    assert groups(tmp_path, head + '''pub struct Many { parts: Vec<Box<dyn Shop>> }
        impl Shop for Many { fn sell(&self, a: i32) -> i32 { for p in &self.parts { p.other(); } 0 }
            fn other(&self) -> i32 { 0 } }''') == {('null_object', 'Shop', 2)}  # Far stays, no composite
    assert not groups(tmp_path, SHOP + '''pub struct Many { parts: Vec<Box<dyn Shop>> }
        impl Shop for Many { fn sell(&self, a: i32) -> i32 { for p in &self.parts { p.sell(a); } 0 }
            fn other(&self) -> i32 { 0 } }''')
