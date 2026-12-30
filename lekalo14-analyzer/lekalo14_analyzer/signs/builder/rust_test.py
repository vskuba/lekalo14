"""Proves the builder sign on small Rust sources: the shapes it must find and the look-alikes it must pass by."""


def test_rust_builder_sets_own_fields_and_makes_another_type(tmp_path, groups):
    assert groups(tmp_path, '''pub struct Order { pub customer: String }
        pub struct OrderBuilder { pub customer: String, pub address: String, pub amount: i32 }
        impl OrderBuilder {
            pub fn customer(mut self, v: String) -> Self { self.customer = v; self }
            pub fn address(mut self, v: String) -> Self { self.address = v; self }
            pub fn amount(mut self, v: i32) -> Self { self.amount = v; self }
            pub fn build(self) -> Order { Order { customer: self.customer } } }''') == {('builder', 'OrderBuilder', 2)}
    # look-alikes: only two setters, and setters that borrow instead of taking self
    assert not groups(tmp_path, '''pub struct Order { pub customer: String }
        pub struct OrderBuilder { pub customer: String, pub address: String }
        impl OrderBuilder {
            pub fn customer(mut self, v: String) -> Self { self.customer = v; self }
            pub fn address(mut self, v: String) -> Self { self.address = v; self }
            pub fn build(self) -> Order { Order { customer: self.customer } } }''')
    assert not groups(tmp_path, '''pub struct Order { pub customer: String }
        pub struct OrderBuilder { pub customer: String, pub address: String, pub amount: i32 }
        impl OrderBuilder {
            pub fn customer(&mut self, v: String) -> &mut Self { self.customer = v; self }
            pub fn address(&mut self, v: String) -> &mut Self { self.address = v; self }
            pub fn amount(&mut self, v: i32) -> &mut Self { self.amount = v; self }
            pub fn build(self) -> Order { Order { customer: self.customer } } }''')
