"""Proves the template method sign on small Rust sources: a trait with a skeleton and the types that write its steps."""
from lekalo14_analyzer.trees import scan_tree

TRAIT = '''pub trait Report {
    fn send(&mut self, text: &str);
    fn sign(&mut self) -> String;
    fn run(&mut self) {
        let head = self.sign();
        self.send(&head);
        self.send("done");
    } }
'''


def seen(tmp_path, text, kind='template_method'):
    (tmp_path / 'a.rs').write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan('rust', str(tmp_path), ['.'])
    assert not bad
    return {(g['name'].split('.')[-1], g['line'], tuple(p.split('.')[-1] for p in g['parts']))
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind}


def test_two_types_write_the_steps_of_the_ready_method(tmp_path):
    text = TRAIT + '''pub struct Mail; impl Report for Mail { fn send(&mut self, text: &str) { println!("{}", text); }
        fn sign(&mut self) -> String { "mail".into() } }
        pub struct Fax; impl Report for Fax { fn send(&mut self, text: &str) { println!("{}", text); }
        fn sign(&mut self) -> String { "fax".into() } }'''
    assert seen(tmp_path, text) == {('Report::run', 5, ('Fax', 'Mail', 'Report'))}


def test_one_find_for_a_parent(tmp_path):
    """Two ready methods walk steps: the one that calls more of them names the find."""
    text = TRAIT + '''pub struct Mail; impl Report for Mail { fn send(&mut self, text: &str) { println!("{}", text); }
        fn sign(&mut self) -> String { println!("s"); "mail".into() } }
        pub struct Fax; impl Report for Fax { fn send(&mut self, text: &str) { println!("{}", text); }
        fn sign(&mut self) -> String { println!("s"); "fax".into() } }
        impl dyn Report { pub fn again(&mut self) { self.sign(); self.sign(); self.send("x"); self.send("y"); } }'''
    assert len(seen(tmp_path, text)) == 1


def test_a_step_may_be_written_only_once_per_type(tmp_path):
    text = TRAIT + '''pub struct Mail; impl Report for Mail { fn send(&mut self, text: &str) { println!("{}", text); }
        fn sign(&mut self) -> String { "mail".into() } }
        pub struct Fax; impl Report for Fax { fn send(&mut self, text: &str) { println!("{}", text); }
        fn sign(&mut self) -> String { "fax".into() } }
        pub struct Telex; impl Report for Telex { fn send(&mut self, text: &str) { println!("{}", text); }
        fn sign(&mut self) -> String { "telex".into() } }'''
    assert seen(tmp_path, text) == {('Report::run', 5, ('Fax', 'Mail', 'Report', 'Telex'))}


def test_a_single_call_handed_on_is_no_skeleton(tmp_path):
    """The ready method only passes its answer along: a short form of the step."""
    text = '''pub trait Report { fn send(&mut self, text: &str) -> String; fn run(&mut self) -> String { self.send("x") } }
        pub struct Mail; impl Report for Mail { fn send(&mut self, text: &str) -> String { text.into() } }
        pub struct Fax; impl Report for Fax { fn send(&mut self, text: &str) -> String { text.into() } }'''
    assert not seen(tmp_path, text)


def test_a_step_written_by_one_type_only_is_no_skeleton(tmp_path):
    text = TRAIT + '''pub trait Other { fn sign(&mut self) -> String; }
        pub struct Mail; impl Report for Mail { fn send(&mut self, text: &str) { println!("{}", text); }
        fn sign(&mut self) -> String { "mail".into() } }
        pub struct Fax; impl Report for Fax { fn send(&mut self, text: &str) { println!("{}", text); }
        fn sign(&mut self) -> String { "fax".into() } }'''
    assert seen(tmp_path, text) == {('Report::run', 5, ('Fax', 'Mail', 'Report'))}
    text2 = TRAIT.replace('fn run(&mut self) {', 'fn run2(&mut self) {').replace('pub trait Report {', 'pub trait Report {')
    one = TRAIT + '''pub struct Mail; impl Report for Mail { fn send(&mut self, text: &str) { println!("{}", text); }
        fn sign(&mut self) -> String { "mail".into() } }'''
    assert not seen(tmp_path / 'only', one) if False else not seen(tmp_path, one)
    del text2


def test_a_step_whose_bodies_are_all_a_constant_is_no_skeleton(tmp_path):
    text = '''pub trait Report { fn send(&mut self, text: &str); fn sign(&mut self) -> i32; fn mark(&mut self) -> i32;
        fn run(&mut self) { let a = self.sign(); let b = self.mark(); self.send("x"); println!("{}", a + b); } }
        pub struct Mail; impl Report for Mail { fn send(&mut self, text: &str) { } fn sign(&mut self) -> i32 { 1 }
            fn mark(&mut self) -> i32 { 3 } }
        pub struct Fax; impl Report for Fax { fn send(&mut self, text: &str) { } fn sign(&mut self) -> i32 { 2 }
            fn mark(&mut self) -> i32 { 4 } }'''
    assert not seen(tmp_path, text)


def test_a_step_that_only_makes_an_object_is_a_factory_method(tmp_path):
    text = '''pub struct Note { pub text: String }
        pub trait Report { fn make(&mut self) -> Note; fn other(&mut self) -> Note;
            fn run(&mut self) { let a = self.make(); let b = self.other(); println!("{}{}", a.text, b.text); } }
        pub struct Mail; impl Report for Mail { fn make(&mut self) -> Note { Note { text: "m".into() } }
            fn other(&mut self) -> Note { Note { text: "x".into() } } }
        pub struct Fax; impl Report for Fax { fn make(&mut self) -> Note { Note { text: "f".into() } }
            fn other(&mut self) -> Note { Note { text: "y".into() } } }'''
    assert not seen(tmp_path, text)


def test_a_step_that_nobody_writes_with_work_is_no_skeleton(tmp_path):
    text = '''pub trait Report { fn send(&mut self, text: &str); fn sign(&mut self);
        fn run(&mut self) { self.sign(); self.send("x"); } }
        pub struct Mail; impl Report for Mail { fn send(&mut self, text: &str) { } fn sign(&mut self) { } }
        pub struct Fax; impl Report for Fax { fn send(&mut self, text: &str) { } fn sign(&mut self) { } }'''
    assert not seen(tmp_path, text)


def test_a_call_on_another_object_is_no_step(tmp_path):
    text = TRAIT.replace('self.send(&head);', 'other.send(&head);').replace('self.send("done");', 'other.send("done");') + \
        '''static other: Mail = Mail;
        pub struct Mail; impl Report for Mail { fn send(&mut self, text: &str) { println!("{}", text); }
        fn sign(&mut self) -> String { "mail".into() } }
        pub struct Fax; impl Report for Fax { fn send(&mut self, text: &str) { println!("{}", text); }
        fn sign(&mut self) -> String { "fax".into() } }'''
    assert not seen(tmp_path, text)


def test_a_skeleton_of_only_ready_methods_is_no_template(tmp_path):
    """The ready method calls hooks the parent itself wrote, even where a type changes them."""
    text = '''pub trait Report { fn send(&mut self, text: &str); fn note(&mut self) { println!("n"); }
        fn head(&mut self) { println!("h"); }
        fn run(&mut self) { self.note(); self.head(); } }
        pub struct Mail; impl Report for Mail { fn send(&mut self, text: &str) { println!("{}", text); }
            fn note(&mut self) { println!("m"); } fn head(&mut self) { println!("m"); } }
        pub struct Fax; impl Report for Fax { fn send(&mut self, text: &str) { println!("{}", text); }
            fn note(&mut self) { println!("f"); } fn head(&mut self) { println!("f"); } }'''
    assert not seen(tmp_path, text)


def test_a_trait_of_the_language_itself_is_no_contract(tmp_path):
    """`Default`, `Display` and their kin: every type may have them, ordering them is no pattern."""
    text = '''pub struct Count { pub hits: i32 }
        pub trait Iterator { fn take(&mut self) -> i32; fn give(&mut self) -> i32;
            fn run(&mut self) { let a = self.take(); let b = self.give(); println!("{}", a + b); } }
        pub struct Mail { pub count: Count }
        impl Iterator for Mail { fn take(&mut self) -> i32 { println!("m"); self.count.hits }
            fn give(&mut self) -> i32 { println!("g"); self.count.hits } }
        pub struct Fax { pub count: Count }
        impl Iterator for Fax { fn take(&mut self) -> i32 { println!("f"); self.count.hits }
            fn give(&mut self) -> i32 { println!("g"); self.count.hits } }'''
    assert not seen(tmp_path, text)


def test_two_getters_over_one_expression_are_no_skeleton(tmp_path):
    """The ready method computes from two getters of stored data: a property, not an order of steps."""
    text = '''pub trait Shape { fn width(&self) -> usize; fn height(&self) -> usize;
        fn area(&self) -> usize { self.width() * self.height() } }
        pub struct Box { pub w: usize, pub h: usize }
        impl Shape for Box { fn width(&self) -> usize { self.w } fn height(&self) -> usize { self.h } }
        pub struct Pair(usize, usize);
        impl Shape for Pair { fn width(&self) -> usize { self.0 } fn height(&self) -> usize { self.1 } }'''
    assert not seen(tmp_path, text)


def test_a_forward_to_another_step_is_a_getter(tmp_path):
    """`fn height(&self) -> usize { self.width() }` hands the other step back: no work stands behind it."""
    text = '''pub trait Shape { fn width(&self) -> usize; fn height(&self) -> usize;
        fn area(&self) -> usize { self.width() + self.height() } }
        pub struct Box { pub w: usize }
        impl Shape for Box { fn width(&self) -> usize { self.w } fn height(&self) -> usize { self.width() } }
        pub struct Pair { pub n: usize }
        impl Shape for Pair { fn width(&self) -> usize { self.n } fn height(&self) -> usize { self.width() } }'''
    assert not seen(tmp_path, text)


def test_one_step_and_a_word_of_its_own_is_a_skeleton(tmp_path):
    """The parent asks one real step and says something of its own around it: the order is the pattern."""
    text = '''pub struct Note { pub text: String }
        pub trait Send2 { fn body(&mut self) -> Note; fn rest(&mut self) -> i32;
            fn ship(&mut self) -> i32 { println!("start"); let one = self.body();
                println!("{}", one.text); self.rest() } }
        pub struct Mail { pub n: i32 }
        impl Send2 for Mail { fn body(&mut self) -> Note { println!("m"); Note { text: "m".into() } }
            fn rest(&mut self) -> i32 { println!("r"); 1 } }
        pub struct Fax { pub n: i32 }
        impl Send2 for Fax { fn body(&mut self) -> Note { println!("f"); Note { text: "f".into() } }
            fn rest(&mut self) -> i32 { println!("r"); 2 } }'''
    assert seen(tmp_path, text) == {('Send2::ship', 3, ('Fax', 'Mail', 'Send2'))}


def test_one_step_and_no_word_of_its_own_is_no_skeleton(tmp_path):
    """The parent calls steps and nothing else: one of them works, the other reads — no order of its own."""
    text = '''pub trait Send2 { fn body(&mut self) -> i32; fn rest(&mut self) -> i32;
        fn ship(&mut self) { self.body(); self.rest(); } }
        pub struct Mail { pub n: i32 }
        impl Send2 for Mail { fn body(&mut self) -> i32 { println!("m"); 1 } fn rest(&mut self) -> i32 { 2 } }
        pub struct Fax { pub n: i32 }
        impl Send2 for Fax { fn body(&mut self) -> i32 { println!("f"); 3 } fn rest(&mut self) -> i32 { 4 } }'''
    assert not seen(tmp_path, text)


def test_a_step_declared_to_give_its_own_type_is_a_factory(tmp_path):
    """Both types make the product through a function declared to give that very type back."""
    text = '''pub struct Note { pub text: String }
        impl Note { pub fn blank() -> Note { Note { text: String::new() } } }
        pub trait Report { fn make(&mut self) -> Note; fn other(&mut self) -> Note;
            fn run(&mut self) { let a = self.make(); let b = self.other(); println!("{}{}", a.text, b.text); } }
        pub struct Mail; impl Report for Mail { fn make(&mut self) -> Note { Note::blank() }
            fn other(&mut self) -> Note { Note::blank() } }
        pub struct Fax; impl Report for Fax { fn make(&mut self) -> Note { Note::blank() }
            fn other(&mut self) -> Note { Note::blank() } }'''
    assert not seen(tmp_path, text)
