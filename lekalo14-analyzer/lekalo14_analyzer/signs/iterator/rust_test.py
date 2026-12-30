"""Proves the iterator sign on small Rust sources: the shapes it must find and the look-alikes it must pass by."""


def test_rust_iterator_walks_its_own_items(tmp_path, groups):
    assert groups(tmp_path, '''pub struct Cart { items: Vec<i32> }
        impl Iterator for Cart { type Item = i32; fn next(&mut self) -> Option<i32> { self.items.pop() } }''') == {
        ('iterator', 'Iterator', 1)}
    assert groups(tmp_path, '''pub struct Cart { items: Vec<i32> }
        impl IntoIterator for Cart { type IntoIter = std::vec::IntoIter<i32>;
            fn into_iter(self) -> Self::IntoIter { self.items.into_iter() } }''') == {('iterator', 'IntoIterator', 1)}
    # look-alikes: an iterator that walks nothing of its own, and a plain Vec field without the trait
    assert not groups(tmp_path, '''pub struct Empty { }
        impl Iterator for Empty { type Item = i32; fn next(&mut self) -> Option<i32> { None } }''')
    assert not groups(tmp_path, '''pub struct Cart { items: Vec<i32> } impl Cart { pub fn pop(&mut self) { self.items.pop(); } }''')
