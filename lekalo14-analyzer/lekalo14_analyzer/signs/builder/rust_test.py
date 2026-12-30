"""Proves the builder sign on small Rust sources: the shapes it must find and the look-alikes it must pass by."""
from lekalo14_analyzer.trees import scan_tree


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


def test_rust_builder_sets_own_fields_and_makes_another_type(tmp_path):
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
