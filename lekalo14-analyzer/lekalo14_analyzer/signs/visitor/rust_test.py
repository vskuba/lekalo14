"""Proves the visitor sign on small Rust sources: the shapes it must find and the look-alikes it must pass by."""


def test_rust_visitor_hands_itself_over(tmp_path, groups):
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
