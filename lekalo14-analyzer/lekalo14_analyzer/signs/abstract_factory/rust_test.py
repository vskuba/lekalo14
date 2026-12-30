"""Proves the abstract factory sign on small Rust sources: two kinds made by two families, and the look-alikes."""
from lekalo14_analyzer.trees import scan_tree

PAIR = '''pub trait Button { fn press(&self); }
    pub trait Checkbox { fn switch(&self); }
    pub trait Factory { fn button(&self) -> Box<dyn Button>; fn checkbox(&self) -> Box<dyn Checkbox>; }
    '''


def seen(tmp_path, text, kind='abstract_factory'):
    (tmp_path / 'a.rs').write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan('rust', str(tmp_path), ['.'])
    assert not bad
    return {(g['name'].split('.')[-1], g['line'], tuple(sorted(p.split('.')[-1] for p in g['parts'])))
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind}


def test_two_families_make_their_own_kinds(tmp_path):
    text = PAIR + '''pub struct MacButton; impl Button for MacButton { fn press(&self) { } }
        pub struct MacBox; impl Checkbox for MacBox { fn switch(&self) { } }
        pub struct WinButton; impl Button for WinButton { fn press(&self) { } }
        pub struct WinBox; impl Checkbox for WinBox { fn switch(&self) { } }
        pub struct Mac; impl Factory for Mac {
            fn button(&self) -> Box<dyn Button> { Box::new(MacButton) }
            fn checkbox(&self) -> Box<dyn Checkbox> { Box::new(MacBox) } }
        pub struct Win; impl Factory for Win {
            fn button(&self) -> Box<dyn Button> { Box::new(WinButton) }
            fn checkbox(&self) -> Box<dyn Checkbox> { Box::new(WinBox) } }'''
    assert seen(tmp_path, text) == {('Factory', 9, ('Factory', 'Mac', 'Win'))}


def test_products_given_by_an_associated_type(tmp_path):
    text = '''pub trait Button { fn press(&self) -> i32; }
        pub trait Checkbox { fn switch(&self) -> i32; }
        pub struct MacButton; impl Button for MacButton { fn press(&self) -> i32 { 1 } }
        pub struct MacBox; impl Checkbox for MacBox { fn switch(&self) -> i32 { 1 } }
        pub struct WinButton; impl Button for WinButton { fn press(&self) -> i32 { 2 } }
        pub struct WinBox; impl Checkbox for WinBox { fn switch(&self) -> i32 { 2 } }
        pub trait Factory { type B: Button; type C: Checkbox;
            fn button(&self) -> Self::B; fn checkbox(&self) -> Self::C; }
        pub struct Mac; impl Factory for Mac { type B = MacButton; type C = MacBox;
            fn button(&self) -> MacButton { MacButton } fn checkbox(&self) -> MacBox { MacBox } }
        pub struct Win; impl Factory for Win { type B = WinButton; type C = WinBox;
            fn button(&self) -> WinButton { WinButton } fn checkbox(&self) -> WinBox { WinBox } }'''
    assert seen(tmp_path, text) == {('Factory', 10, ('Factory', 'Mac', 'Win'))}


def test_one_method_making_plain_data_is_no_factory(tmp_path):
    text = '''pub trait Factory { fn button(&self) -> Box<i32>; fn count(&self) -> i32; }
        pub struct Mac; impl Factory for Mac { fn button(&self) -> Box<i32> { Box::new(1) } fn count(&self) -> i32 { 2 } }
        pub struct Win; impl Factory for Win { fn button(&self) -> Box<i32> { Box::new(3) } fn count(&self) -> i32 { 4 } }'''
    assert not seen(tmp_path, text)


def test_two_methods_of_one_class_are_two_factory_methods(tmp_path):
    """Both demanded methods give the same class back, and both families make it: no two kinds."""
    text = '''pub struct Part { pub id: i32 }
        pub trait Factory { fn first(&self) -> Part; fn second(&self) -> Part; }
        pub struct Mac; impl Factory for Mac { fn first(&self) -> Part { Part { id: 1 } }
            fn second(&self) -> Part { Part { id: 2 } } }
        pub struct Win; impl Factory for Win { fn first(&self) -> Part { Part { id: 3 } }
            fn second(&self) -> Part { Part { id: 4 } } }'''
    assert not seen(tmp_path, text)


def test_two_methods_of_one_kind_are_two_factory_methods(tmp_path):
    """Both demanded methods give the same kind back: one product family, not an abstract factory."""
    text = '''pub trait Part { fn id(&self) -> i32; }
        pub struct One; impl Part for One { fn id(&self) -> i32 { 1 } }
        pub struct Two; impl Part for Two { fn id(&self) -> i32 { 2 } }
        pub struct Three; impl Part for Three { fn id(&self) -> i32 { 3 } }
        pub struct Four; impl Part for Four { fn id(&self) -> i32 { 4 } }
        pub trait Factory { fn first(&self) -> Box<dyn Part>; fn second(&self) -> Box<dyn Part>; }
        pub struct Mac; impl Factory for Mac { fn first(&self) -> Box<dyn Part> { Box::new(One) }
            fn second(&self) -> Box<dyn Part> { Box::new(Two) } }
        pub struct Win; impl Factory for Win { fn first(&self) -> Box<dyn Part> { Box::new(Three) }
            fn second(&self) -> Box<dyn Part> { Box::new(Four) } }'''
    assert not seen(tmp_path, text)


def test_one_family_only_is_no_abstract_factory(tmp_path):
    text = PAIR + '''pub struct MacButton; impl Button for MacButton { fn press(&self) { } }
        pub struct MacBox; impl Checkbox for MacBox { fn switch(&self) { } }
        pub struct Mac; impl Factory for Mac {
            fn button(&self) -> Box<dyn Button> { Box::new(MacButton) }
            fn checkbox(&self) -> Box<dyn Checkbox> { Box::new(MacBox) } }'''
    assert not seen(tmp_path, text)


def test_two_families_making_the_same_classes_are_not_two(tmp_path):
    text = PAIR + '''pub struct Shared; impl Button for Shared { fn press(&self) { } }
        pub struct Other; impl Checkbox for Other { fn switch(&self) { } }
        pub struct Mac; impl Factory for Mac {
            fn button(&self) -> Box<dyn Button> { Box::new(Shared) }
            fn checkbox(&self) -> Box<dyn Checkbox> { Box::new(Other) } }
        pub struct Win; impl Factory for Win {
            fn button(&self) -> Box<dyn Button> { Box::new(Shared) }
            fn checkbox(&self) -> Box<dyn Checkbox> { Box::new(Other) } }'''
    assert not seen(tmp_path, text)


def test_a_family_making_only_one_of_the_kinds_is_not_enough(tmp_path):
    text = PAIR + '''pub struct Shared; impl Button for Shared { fn press(&self) { } }
        pub struct MacBox; impl Checkbox for MacBox { fn switch(&self) { } }
        pub struct Mac; impl Factory for Mac {
            fn button(&self) -> Box<dyn Button> { Box::new(Shared) }
            fn checkbox(&self) -> Box<dyn Checkbox> { Box::new(MacBox) } }
        pub struct Win; impl Factory for Win {
            fn button(&self) -> Box<dyn Button> { Box::new(Shared) }
            fn checkbox(&self) -> Box<dyn Checkbox> { Box::new(Shared) } }'''
    assert not seen(tmp_path, text)


def test_a_method_that_only_gives_a_held_object_makes_nothing(tmp_path):
    text = '''pub struct Part { pub id: i32 }
        pub struct Other { pub id: i32 }
        pub trait Factory { fn first(&self) -> Part; fn second(&self) -> Other; }
        pub struct Mac { a: Part, b: Other }
        impl Factory for Mac { fn first(&self) -> Part { self.a } fn second(&self) -> Other { self.b } }
        pub struct Win { a: Part, b: Other }
        impl Factory for Win { fn first(&self) -> Part { self.a } fn second(&self) -> Other { self.b } }'''
    assert not seen(tmp_path, text)


def test_a_maker_declared_to_give_its_own_type(tmp_path):
    """`MacButton::from_key()` counts because the project declares it to give `MacButton` back."""
    text = '''pub trait Button { fn press(&self); }
        pub trait Checkbox { fn switch(&self); }
        pub struct MacButton; impl Button for MacButton { fn press(&self) { } }
        impl MacButton { pub fn from_key() -> MacButton { MacButton } }
        pub struct MacBox; impl Checkbox for MacBox { fn switch(&self) { } }
        impl MacBox { pub fn from_key() -> MacBox { MacBox } }
        pub struct WinButton; impl Button for WinButton { fn press(&self) { } }
        pub struct WinBox; impl Checkbox for WinBox { fn switch(&self) { } }
        pub trait Factory { fn button(&self) -> Box<dyn Button>; fn checkbox(&self) -> Box<dyn Checkbox>; }
        pub struct Mac; impl Factory for Mac {
            fn button(&self) -> Box<dyn Button> { Box::new(MacButton::from_key()) }
            fn checkbox(&self) -> Box<dyn Checkbox> { Box::new(MacBox::from_key()) } }
        pub struct Win; impl Factory for Win {
            fn button(&self) -> Box<dyn Button> { Box::new(WinButton) }
            fn checkbox(&self) -> Box<dyn Checkbox> { Box::new(WinBox) } }'''
    assert seen(tmp_path, text) == {('Factory', 11, ('Factory', 'Mac', 'Win'))}


def test_a_call_that_declares_nothing_makes_no_product(tmp_path):
    """The word `from_key` proves nothing: no declaration says what it gives back."""
    text = '''pub trait Button { fn press(&self); }
        pub trait Checkbox { fn switch(&self); }
        pub struct MacButton; impl Button for MacButton { fn press(&self) { } }
        pub struct MacBox; impl Checkbox for MacBox { fn switch(&self) { } }
        pub struct WinButton; impl Button for WinButton { fn press(&self) { } }
        pub struct WinBox; impl Checkbox for WinBox { fn switch(&self) { } }
        fn from_key() { }
        pub trait Factory { fn button(&self) -> Box<dyn Button>; fn checkbox(&self) -> Box<dyn Checkbox>; }
        pub struct Mac; impl Factory for Mac {
            fn button(&self) -> Box<dyn Button> { Box::new(from_key()) }
            fn checkbox(&self) -> Box<dyn Checkbox> { Box::new(MacBox) } }
        pub struct Win; impl Factory for Win {
            fn button(&self) -> Box<dyn Button> { Box::new(WinButton) }
            fn checkbox(&self) -> Box<dyn Checkbox> { Box::new(WinBox) } }'''
    assert not seen(tmp_path, text)
