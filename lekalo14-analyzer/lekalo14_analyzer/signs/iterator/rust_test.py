"""Proves the iterator sign on small Rust sources: the shapes it must find and the look-alikes it must pass by."""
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


def test_rust_iterator_walks_its_own_items(tmp_path):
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
