"""Proves the proxy sign on small Rust sources: the shapes it must find and the look-alikes it must pass by."""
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


def test_rust_proxy_lets_the_call_through_only_on_a_condition(tmp_path):
    assert groups(tmp_path, SHOP + '''pub struct Guard { inner: Box<dyn Shop>, enabled: bool }
        impl Shop for Guard { fn sell(&self, a: i32) -> i32 { if self.enabled { self.inner.sell(a) } else { 0 } }
            fn other(&self) -> i32 { 0 } }''') == {('proxy', 'Shop', 1)}
    # look-alikes: unconditional pass is a decorator, a bound next one is a chain
    assert groups(tmp_path, SHOP + '''pub struct Wrap { inner: Box<dyn Shop> }
        impl Shop for Wrap { fn sell(&self, a: i32) -> i32 { self.inner.sell(a) } fn other(&self) -> i32 { 0 } }''') == {
        ('decorator', 'Shop', 1)}
    assert groups(tmp_path, SHOP + '''pub struct Chain { next: Option<Box<dyn Shop>> }
        impl Shop for Chain { fn sell(&self, a: i32) -> i32 { if let Some(n) = &self.next { n.sell(a) } else { 0 } }
            fn other(&self) -> i32 { 0 } }''') == {('chain_of_responsibility', 'Shop', 1)}
