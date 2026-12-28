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


SHOP = 'pub trait Shop { fn sell(&self, a: i32) -> i32; fn other(&self) -> i32; }\n'


def test_rust_decorator_wraps_box_dyn_and_generic(tmp_path):
    assert groups(tmp_path, SHOP + '''pub struct Wrap { inner: Box<dyn Shop> }
        impl Shop for Wrap { fn sell(&self, a: i32) -> i32 { self.inner.sell(a) + 1 } fn other(&self) -> i32 { 0 } }''') == {
        ('decorator', 'Shop', 1)}
    assert groups(tmp_path, SHOP + '''pub struct GenericWrap<T: Shop> { inner: T }
        impl<T: Shop> Shop for GenericWrap<T> { fn sell(&self, a: i32) -> i32 { self.inner.sell(a) } fn other(&self) -> i32 { 0 } }''') == {
        ('decorator', 'Shop', 1)}
    # look-alikes: a box of another trait, and a bound that is not the trait of the impl
    assert not groups(tmp_path, SHOP + '''pub trait Other { fn sell(&self, a: i32) -> i32; }
        pub struct Wrap { inner: Box<dyn Other> }
        impl Shop for Wrap { fn sell(&self, a: i32) -> i32 { self.inner.sell(a) } fn other(&self) -> i32 { 0 } }''')
    assert not groups(tmp_path, SHOP + '''pub struct GenericWrap<T: Clone> { inner: T }
        impl<T: Shop> Shop for GenericWrap<T> { fn sell(&self, a: i32) -> i32 { self.inner.sell(a) } fn other(&self) -> i32 { 0 } }''')
    # a concrete field that does not implement the trait is not a wrapper of it
    assert not groups(tmp_path, SHOP + '''pub struct Far; impl Far { pub fn sell(&self, a: i32) -> i32 { 0 } }
        pub struct Wrap { inner: Far }
        impl Shop for Wrap { fn sell(&self, a: i32) -> i32 { self.inner.sell(a) } fn other(&self) -> i32 { 0 } }''')


def test_rust_proxy_lets_the_call_through_only_on_a_condition(tmp_path):
    assert groups(tmp_path, SHOP + '''pub struct Guard { inner: Box<dyn Shop>, enabled: bool }
        impl Shop for Guard { fn sell(&self, a: i32) -> i32 { if self.enabled { self.inner.sell(a) } else { 0 } }
            fn other(&self) -> i32 { 0 } }''') == {('proxy', 'Shop', 1)}
    # look-alikes: unconditional pass is a decorator, a bound next one is a chain
    assert groups(tmp_path, SHOP + '''pub struct Wrap { inner: Box<dyn Shop> }
        impl Shop for Wrap { fn sell(&self, a: i32) -> i32 { self.inner.sell(a) } fn other(&self) -> i32 { 0 } }''') == {
        ('decorator', 'Shop', 1)}
    assert groups(tmp_path, SHOP + '''pub struct Chain { next: Option<Box<dyn Shop>> }
        impl Shop for Chain { fn sell(&self, a: i32) -> i32 { if let Some(n) = &self.next { n.sell(a) } else { 0 } }
            fn other(&self) -> i32 { 0 } }''') == {('chain_of_responsibility', 'Shop', 1)}


def test_rust_chain_passes_to_the_next_one_or_works_itself(tmp_path):
    assert groups(tmp_path, SHOP + '''pub struct Chain { next: Option<Box<dyn Shop>> }
        impl Shop for Chain { fn sell(&self, a: i32) -> i32 { if let Some(n) = &self.next { n.sell(a) } else { 0 } }
            fn other(&self) -> i32 { 0 } }''') == {('chain_of_responsibility', 'Shop', 1)}
    assert groups(tmp_path, SHOP + '''pub struct Chain { next: Option<Box<dyn Shop>> }
        impl Shop for Chain { fn sell(&self, a: i32) -> i32 { if a < 5 { return a * 2; } if let Some(n) = &self.next { n.sell(a) } else { 0 } }
            fn other(&self) -> i32 { 0 } }''') == {('chain_of_responsibility', 'Shop', 1)}
    # look-alikes: no next one at all, and a next one called without any condition
    assert not groups(tmp_path, SHOP + '''pub struct Only { }
        impl Shop for Only { fn sell(&self, a: i32) -> i32 { a * 2 } fn other(&self) -> i32 { 0 } }''')
    assert groups(tmp_path, SHOP + '''pub struct Wrap { next: Box<dyn Shop> }
        impl Shop for Wrap { fn sell(&self, a: i32) -> i32 { self.next.sell(a) } fn other(&self) -> i32 { 0 } }''') == {
        ('decorator', 'Shop', 1)}


def test_rust_composite_calls_the_same_method_on_each(tmp_path):
    # `Far` answers the trait with nothing everywhere: beside the composite it is the null object of `Shop`
    head = SHOP + '''pub struct Far; impl Shop for Far { fn sell(&self, a: i32) -> i32 { 0 } fn other(&self) -> i32 { 0 } }
        '''
    assert groups(tmp_path, head + '''pub struct Many { parts: Vec<Box<dyn Shop>> }
        impl Shop for Many { fn sell(&self, a: i32) -> i32 { for p in &self.parts { p.sell(a); } 0 }
            fn other(&self) -> i32 { 0 } }''') == {('composite', 'Shop', 1), ('null_object', 'Shop', 2)}
    assert groups(tmp_path, head + '''pub struct Many { parts: Vec<Box<dyn Shop>> }
        impl Shop for Many { fn sell(&self, a: i32) -> i32 { self.parts.iter().for_each(|p| { p.sell(a); }); 0 }
            fn other(&self) -> i32 { 0 } }''') == {('composite', 'Shop', 1), ('null_object', 'Shop', 2)}
    # look-alikes: a different method on each, and a lone holder with no other type of the trait
    assert groups(tmp_path, head + '''pub struct Many { parts: Vec<Box<dyn Shop>> }
        impl Shop for Many { fn sell(&self, a: i32) -> i32 { for p in &self.parts { p.other(); } 0 }
            fn other(&self) -> i32 { 0 } }''') == {('null_object', 'Shop', 2)}  # Far stays, no composite
    assert not groups(tmp_path, SHOP + '''pub struct Many { parts: Vec<Box<dyn Shop>> }
        impl Shop for Many { fn sell(&self, a: i32) -> i32 { for p in &self.parts { p.sell(a); } 0 }
            fn other(&self) -> i32 { 0 } }''')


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


def test_rust_pipes_and_filters_take_the_same_data_on(tmp_path):
    head = '''pub fn validate(data: String) -> String { data }
        pub fn sanitize(data: String) -> String { data }
        pub fn enrich(data: String) -> String { data }
        '''
    assert groups(tmp_path, head + '''pub fn run(data: String) -> String {
            let mut data = validate(data); data = sanitize(data); data = enrich(data); data }''') == {
        ('pipes_and_filters', 'run', 3)}
    assert groups(tmp_path, '''pub fn validate(data: Result<String, String>) -> Result<String, String> { data }
        pub fn sanitize(data: String) -> String { data }
        pub fn enrich(data: String) -> String { data }
        pub fn audit(data: String) -> String { data }
        pub fn run(data: Result<String, String>) -> Result<String, String> {
            validate(data).map(|s| sanitize(s)).map(|s| enrich(s)).map(|s| audit(s)) }''') == {
        ('pipes_and_filters', 'run', 3)}
    # look-alikes: only two filters, and the same filter twice
    assert not groups(tmp_path, head + '''pub fn run(data: String) -> String {
            let mut data = validate(data); data = sanitize(data); data }''')
    assert not groups(tmp_path, head + '''pub fn run(data: String) -> String {
            let mut data = validate(data); data = sanitize(data); data = sanitize(data); data }''')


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


def test_rust_state_holds_a_box_and_the_states_go_on(tmp_path):
    head = '''pub trait State { fn next(&mut self) -> Box<dyn State>; }
        pub struct Locked; impl State for Locked { fn next(&mut self) -> Box<dyn State> { Box::new(Unlocked) } }
        pub struct Unlocked; impl State for Unlocked { fn next(&mut self) -> Box<dyn State> { Box::new(Locked) } }
        pub struct Audited; impl State for Audited { fn next(&mut self) -> Box<dyn State> { Box::new(Locked) } }
        '''
    assert groups(tmp_path, head + '''pub struct Machine { state: Box<dyn State> }''') == {('state', 'State', 3)}
    # look-alikes: only two states, and states that never return the next one
    assert not groups(tmp_path, '''pub trait State { fn next(&mut self) -> Box<dyn State>; }
        pub struct Locked; impl State for Locked { fn next(&mut self) -> Box<dyn State> { Box::new(Unlocked) } }
        pub struct Unlocked; impl State for Unlocked { fn next(&mut self) -> Box<dyn State> { Box::new(Locked) } }
        pub struct Machine { state: Box<dyn State> }''')
    assert not groups(tmp_path, '''pub trait State { fn next(&mut self); }
        pub struct Locked; impl State for Locked { fn next(&mut self) { } }
        pub struct Unlocked; impl State for Unlocked { fn next(&mut self) { } }
        pub struct Audited; impl State for Audited { fn next(&mut self) { } }
        pub struct Machine { state: Box<dyn State> }''')


def test_rust_one_wrapper_is_one_pattern(tmp_path):
    """One method always passes the call on, the other only on a condition: one decorator, not two patterns."""
    assert groups(tmp_path, SHOP + '''pub struct Wrap { inner: Box<dyn Shop>, open: bool }
        impl Shop for Wrap { fn sell(&self, a: i32) -> i32 { if self.open { self.inner.sell(a) } else { 0 } }
            fn other(&self) -> i32 { self.inner.other() } }''') == {('decorator', 'Shop', 1)}


def test_rust_two_sides_and_everyday_traits_are_no_wrappers(tmp_path):
    """A pair with two sides, and printing passed to a field."""
    assert not groups(tmp_path, SHOP + '''pub struct Pair { left: Box<dyn Shop>, right: Box<dyn Shop> }
        impl Shop for Pair { fn sell(&self, a: i32) -> i32 { self.left.sell(a) } fn other(&self) -> i32 { self.right.other() } }''')
    assert not groups(tmp_path, '''use std::fmt; pub struct Kind; pub struct Fault { kind: Kind, parts: Vec<Kind> }
        impl fmt::Display for Kind { fn fmt(&self, f: &mut fmt::Formatter) -> fmt::Result { f.write_str("k") } }
        impl fmt::Display for Fault { fn fmt(&self, f: &mut fmt::Formatter) -> fmt::Result {
            for part in &self.parts { part.fmt(f)?; } self.kind.fmt(f) } }''')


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
