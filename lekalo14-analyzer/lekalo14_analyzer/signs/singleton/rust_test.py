"""Proves the singleton sign on small Rust sources: the shapes it must find and the look-alikes it must pass by."""


def test_rust_singleton_is_given_by_one_function(tmp_path, groups):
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
