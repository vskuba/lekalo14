"""Proves the composite sign on small Rust sources: the shapes it must find and the look-alikes it must pass by."""

SHOP = 'pub trait Shop { fn sell(&self, a: i32) -> i32; fn other(&self) -> i32; }\n'


def test_rust_composite_calls_the_same_method_on_each(tmp_path, groups):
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
