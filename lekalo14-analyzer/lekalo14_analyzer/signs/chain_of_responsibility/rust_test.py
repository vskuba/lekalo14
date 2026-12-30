"""Proves the chain of responsibility sign on small Rust sources: the shapes it must find and the look-alikes it must pass by."""

SHOP = 'pub trait Shop { fn sell(&self, a: i32) -> i32; fn other(&self) -> i32; }\n'


def test_rust_chain_passes_to_the_next_one_or_works_itself(tmp_path, groups):
    assert groups(tmp_path, SHOP + '''pub struct Chain { next: Option<Box<dyn Shop>> }
        impl Shop for Chain { fn sell(&self, a: i32) -> i32 { if let Some(n) = &self.next { n.sell(a) } else { 0 } }
            fn other(&self) -> i32 { 0 } }''') == {('chain_of_responsibility', 'Shop', 1)}
    assert groups(tmp_path, SHOP + '''pub struct Chain { next: Option<Box<dyn Shop>> }
        impl Shop for Chain { fn sell(&self, a: i32) -> i32 { if a < 5 { return a * 2; } if let Some(n) = &self.next { n.sell(a) } else { 0 } }
            fn other(&self) -> i32 { 0 } }''') == {('chain_of_responsibility', 'Shop', 1)}
    # look-alikes: no next one at all, and a next one called without any condition
    assert not groups(tmp_path, SHOP + '''pub struct Only { }
        impl Shop for Only { fn sell(&self, a: i32) -> i32 { a * 2 } fn other(&self) -> i32 { 0 } }''')
    assert groups(tmp_path, SHOP + '''pub struct Wrap { next: Box<dyn Shop> }
        impl Shop for Wrap { fn sell(&self, a: i32) -> i32 { self.next.sell(a) } fn other(&self) -> i32 { 0 } }''') == {
        ('decorator', 'Shop', 1)}
