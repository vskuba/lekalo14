"""Small Rust programs with a known answer, one pattern at a time: what must be found, and what must not."""
from lekalo14_analyzer.trees import scan_tree
from lekalo14_analyzer.trees.rust_signs import test_mark as is_test_mark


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












def test_rust_attributes_that_make_code_of_tests():
    for raw in ('#[test]', '#[tokio::test]', '#[actix_web::test(flavor = "x")]', '#[db_test]', '#[rstest]', '#[test_context(Data)]',
                '#[cfg(test)]', '#[cfg(all(unix, test))]', '#[cfg(doctest)]', '#[cfg_attr(not(target_os = "wasi"), test)]',
                '#[cfg_attr(miri, tokio::test(flavor = "x"))]', '#[wasm_bindgen_test]'):
        assert is_test_mark(raw), raw


def test_rust_attributes_that_only_speak_of_tests():
    for raw in ('#[cfg(not(test))]', '#[cfg(any(unix, not(any(test, miri))))]', '#[cfg_attr(test, derive(PartialEq))]',
                '#[cfg_attr(not(test), warn(missing_docs))]', '#[get("/test")]', '#[arg(value_name = "ID|latest")]',
                '#[latest]', '#[cfg(feature = "test-utils")]', '#[doc = "a test"]'):
        assert not is_test_mark(raw), raw


def test_rust_code_left_out_of_tests_stays_in_the_logic(tmp_path):
    at, _bad = scanned(tmp_path, {'lib.rs': """
#[cfg(not(test))]
pub fn real() -> u8 { 1 }

#[get("/test")]
pub fn route() -> u8 { 2 }

#[test]
/// a comment between
fn proof() { real(); }
"""})
    methods = {name for one in at.values() for name in one['methods']}
    assert {'real', 'route'} <= methods and 'proof' not in methods
