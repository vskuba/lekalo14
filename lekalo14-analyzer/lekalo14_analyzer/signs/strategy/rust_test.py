"""Proves the strategy sign on small Rust sources: the shapes it must find and the look-alikes it must pass by."""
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


def test_rust_strategy_takes_one_of_a_table_by_key(tmp_path):
    head = '''pub fn f_a(a: i32) -> i32 { a + 1 }
        pub fn f_b(a: i32) -> i32 { a + 2 }
        pub fn f_c(a: i32) -> i32 { a + 3 }
        '''
    assert groups(tmp_path, head + '''pub const HANDLERS: &[(&str, fn(i32) -> i32)] =
            &[("a", f_a), ("b", f_b), ("c", f_c)];
        pub fn run(key: &str, a: i32) -> i32 { HANDLERS.iter().find(|h| h.0 == key).map(|h| (h.1)(a)).unwrap_or(0) }''') == {
        ('strategy', 'HANDLERS', 3)}
    assert groups(tmp_path, head + '''use std::collections::HashMap;
        pub fn handlers() -> HashMap<&'static str, fn(i32) -> i32> {
            let mut m = HashMap::new(); m.insert("a", f_a); m.insert("b", f_b); m.insert("c", f_c); m }
        pub fn run(m: &HashMap<&str, fn(i32) -> i32>, key: &str, a: i32) -> i32 {
            m.get(key).copied().map(|f| f(a)).unwrap_or(0) }''') == {('strategy', 'handlers', 3)}
    # look-alikes: only two entries in the table, and a match on an enum is not a table
    assert not groups(tmp_path, '''pub fn f_a(a: i32) -> i32 { a + 1 }
        pub fn f_b(a: i32) -> i32 { a + 2 }
        pub const HANDLERS: &[(&str, fn(i32) -> i32)] = &[("a", f_a), ("b", f_b)];
        pub fn run(key: &str, a: i32) -> i32 { HANDLERS.iter().find(|h| h.0 == key).map(|h| (h.1)(a)).unwrap_or(0) }''')
    assert not groups(tmp_path, head + '''pub enum Kind { A, B, C }
        pub fn run(kind: Kind, a: i32) -> i32 { match kind { Kind::A => f_a(a), Kind::B => f_b(a), Kind::C => f_c(a) } }''')
