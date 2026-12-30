"""Proves the singleton sign on small Rust sources: the shapes it must find and the look-alikes it must pass by."""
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


def test_rust_singleton_is_given_by_one_function(tmp_path):
    assert groups(tmp_path, '''pub struct Shopper;
        pub static SHOPPER: std::sync::OnceLock<Shopper> = std::sync::OnceLock::new();
        pub fn shopper() -> &'static Shopper { SHOPPER.get_or_init(Shopper::new) }''') == {('singleton', 'Shopper', 1)}
    # look-alikes: a static of a type that is not of this project, and two functions asking it
    assert not groups(tmp_path, '''pub static TEXT: std::sync::OnceLock<String> = std::sync::OnceLock::new();
        pub fn text() -> &'static String { TEXT.get_or_init(|| String::new()) }''')
    assert not groups(tmp_path, '''pub struct Shopper;
        pub static SHOPPER: std::sync::OnceLock<Shopper> = std::sync::OnceLock::new();
        pub fn shopper() -> &'static Shopper { SHOPPER.get_or_init(Shopper::new) }
        pub fn again() -> &'static Shopper { SHOPPER.get().expect("made") }''')
