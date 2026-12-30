"""Proves the proxy sign on small Rust sources: the shapes it must find and the look-alikes it must pass by."""

SHOP = 'pub trait Shop { fn sell(&self, a: i32) -> i32; fn other(&self) -> i32; }\n'


def test_rust_proxy_lets_the_call_through_only_on_a_condition(tmp_path, groups):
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
