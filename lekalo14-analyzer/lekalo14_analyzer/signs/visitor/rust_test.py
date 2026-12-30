"""Proves the visitor sign on small Rust sources: the shapes it must find and the look-alikes it must pass by."""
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


def test_rust_visitor_hands_itself_over(tmp_path):
    assert groups(tmp_path, '''pub trait Visitor { fn visit_target(&self, one: &Target); }
        pub struct Target;
        impl Target { pub fn accept(&self, visitor: &dyn Visitor) { visitor.visit_target(self); } }''') == {
        ('visitor', 'Visitor', 1)}
    # look-alikes: handed over by reference, and a method that is not called accept
    assert not groups(tmp_path, '''pub trait Visitor { fn visit_target(&self, one: &Target); }
        pub struct Target;
        impl Target { pub fn accept(&self, visitor: &dyn Visitor) { visitor.visit_target(&self); } }''')
    assert not groups(tmp_path, '''pub trait Visitor { fn visit_target(&self, one: &Target); }
        pub struct Target;
        impl Target { pub fn dispatch(&self, visitor: &dyn Visitor) { visitor.visit_target(self); } }''')
