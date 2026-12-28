"""How design patterns look in the words of Rust.

The reader of the language finds a pattern by the shape of the code, not by names of types: an `impl Trait for X`
whose type holds `Box<dyn Trait>`, or a generic field bounded by the same trait, is a wrapper of its own interface.
The answer is the same for every language: a record gets `groups`, each {kind, name, file, line, parts}.
"""
import importlib, os, pkgutil, re

from .nodes import base, text
from ..sign_groups import Types, add, one_name_per_class
from ..signs import rust as rust_folder

BOXES = {'Box', 'Arc', 'Rc'}
# Traits every type may have: printing, comparing, copying. Passing such a call to a field is no pattern.
EVERYDAY = {'Display', 'Debug', 'Clone', 'Copy', 'PartialEq', 'Eq', 'PartialOrd', 'Ord', 'Hash', 'Default', 'Drop',
            'From', 'Into', 'TryFrom', 'TryInto', 'AsRef', 'AsMut', 'Borrow', 'Deref', 'DerefMut', 'ToString', 'FromStr',
            'Error', 'Serialize', 'Deserialize', 'Iterator', 'IntoIterator'}
LITERALS = {'string_literal', 'integer_literal', 'boolean_literal', 'float_literal'}
# Maps, lists and plain data: a field of these holds no object of its own, only values.
MAPS = {'HashMap', 'BTreeMap', 'IndexMap', 'FxHashMap', 'DashMap', 'OrderedMap', 'SmallMap', 'MultiMap'}
CONTAINERS = {'Vec', 'VecDeque', 'LinkedList', 'BinaryHeap', 'HashSet', 'BTreeSet', 'Slab', 'Array'}
LAZY = {'Option', 'OnceCell', 'OnceLock', 'LazyLock', 'Lazy', 'RefCell', 'Cell', 'Mutex', 'RwLock', 'Cow'}
PLAIN = {'String', 'OsString', 'OsStr', 'PathBuf', 'Path', 'CStr', 'CString', 'SocketAddr', 'IpAddr', 'Ipv4Addr',
         'Ipv6Addr', 'Duration', 'Instant', 'SystemTime', 'NaiveDate', 'NaiveDateTime', 'Uri', 'HeaderMap', 'ByteBuf',
         'NonZeroU8', 'NonZeroU16', 'NonZeroU32', 'NonZeroU64', 'NonZeroUsize', 'NonZeroI32', 'NonZeroI64'}


NOT_CALL = re.compile(r'\bnot\s*\((?:[^()]|\([^()]*\))*\)')
TEST_NAME = re.compile(r'(?:^|[_:])(?:rs|prop|quick)?test')


def test_mark(raw):
    """Whether one attribute makes its item code of tests: #[test], #[tokio::test], #[cfg(test)].

    Code under #[cfg(not(test))] is code of the project, and so is a type that only gets a derive for the tests.
    The words inside quotes prove nothing: #[get("/test")] is a route.
    """
    mark = re.sub(r'"[^"]*"', '', raw)
    name = re.match(r'#!?\s*\[\s*([\w:]+)', mark)
    if name is None:
        return False
    if name[1] == 'cfg':
        return re.search(r'\b(?:doc)?test\b', NOT_CALL.sub('', mark)) is not None
    if name[1] == 'cfg_attr':
        return re.search(r',\s*(?:\w+::)*test\s*[(,)]', mark) is not None
    return TEST_NAME.search(name[1]) is not None


def test_marked(node):
    """Whether the item, or a holder of it, stands under an attribute of tests."""
    one = node
    while one is not None:
        before = one.prev_named_sibling
        while before is not None and before.type in ('attribute_item', 'line_comment', 'block_comment'):
            if before.type == 'attribute_item' and test_mark(text(before)):
                return True
            before = before.prev_named_sibling
        one = one.parent
    return False


def uses_crate(source, crate):
    """Whether this file writes a `use` or an `extern crate` rooted at the crate at file level."""
    for one in source.tree.named_children:
        if one.type not in ('use_declaration', 'extern_crate_declaration') or test_marked(one):
            continue
        raw = text(one)
        if one.type == 'use_declaration':
            found = re.search(r'\buse\s+(?:::)?([A-Za-z_][A-Za-z0-9_]*)', raw)
            if found and found.group(1) == crate:
                return True
        else:
            found = re.search(r'\bextern\s+crate\s+([A-Za-z_][A-Za-z0-9_]*)', raw)
            if found and found.group(1) == crate:
                return True
    return False


def module_items(node):
    """The items of a module and of the modules inside it, without walking function or type bodies."""
    for one in node.named_children:
        if one.type == 'attribute_item':
            continue
        yield one
        if one.type == 'mod_item' and one.child_by_field_name('body') is not None:
            yield from module_items(one.child_by_field_name('body'))


def patterns():
    """The signs of the folder signs/rust: every file brings one pattern, the reader knows no pattern by name."""
    folder = os.path.dirname(rust_folder.__file__)
    found = []
    for one in pkgutil.iter_modules([folder]):
        if one.name.endswith('_test'):
            continue
        module = importlib.import_module(rust_folder.__name__ + '.' + one.name)
        for value in vars(module).values():
            if isinstance(value, type) and value.__module__ == module.__name__ \
                    and callable(getattr(value, 'read', None)) and callable(getattr(value, 'join', None)):
                found.append(value())
                break
    return found


def walk(node):
    queue = [node]
    while queue:
        one = queue.pop()
        yield one
        queue += reversed(one.named_children)


def head(node):
    """The last name of a type: Box<dyn T> -> Box, std::sync::OnceLock<T> -> OnceLock, &mut T -> T."""
    while node is not None and node.type in ('reference_type', 'parenthesized_expression', 'bounded_type'):
        node = node.child_by_field_name('type') or (node.named_children[0] if node.named_children else None)
    return base(node).split('.')[-1] if node is not None else ''


def type_args(node):
    """The values inside a generic type: Vec<T> -> [T]."""
    rows = next((one for one in node.named_children if one.type == 'type_arguments'), None)
    return list(rows.named_children) if rows is not None else []


def map_held(node):
    """What a map field holds: (key node, value node) for HashMap<K, V>, BTreeMap<K, V>, None otherwise."""
    if node is None or head(node) not in MAPS:
        return None
    args = type_args(node)
    return (args[0], args[1]) if len(args) == 2 else None


def kept(node):
    """An object or a function behind the type of a field: a trait object, a box, a reference, an Option.
    ('dyn', trait) | ('concrete', type) | ('fn', '') | None for plain data and containers."""
    while node is not None and node.type == 'bounded_type':
        node = node.child_by_field_name('type') or (node.named_children[0] if node.named_children else None)
    if node is None:
        return None
    if node.type in ('function_pointer_type', 'closure_expression') or head(node) == 'fn':
        return 'fn', ''
    one = held(node)
    if one:
        return one
    if node.type in ('type_identifier', 'scoped_type_identifier'):
        word = base(node)
        if plain(word) or word.split('.')[-1] in CONTAINERS | MAPS | LAZY:
            return None
        return 'concrete', word
    return None


def kept_item(node):
    """What a list, or a map of lists, holds: the answer of kept() for its items, or None."""
    if node is None:
        return None
    word = head(node)
    if word in ('Vec', 'VecDeque', 'BinaryHeap'):
        args = type_args(node)
        return kept(args[0]) if args else None
    if word in MAPS:
        args = type_args(node)
        return kept_item(args[1]) if len(args) == 2 else None
    return kept(node)


def plain(word):
    """Plain data of the language: a number, text, a byte, a path, an address."""
    return (word or '').split('.')[-1] in PLAIN


def given_nodes(parameters):
    """(name, type node) of every value a function takes, the object itself aside."""
    out = []
    for one in parameters.named_children if parameters is not None else []:
        if one.type in ('parameter', 'spread_parameter', 'formal_parameter'):
            named = one.child_by_field_name('pattern') or one.child_by_field_name('name')
            kind = one.child_by_field_name('type')
            if named is not None and kind is not None:
                out.append((text(named), kind))
    return out


def held(node):
    """What a field holds: ('dyn', trait) for Box<dyn T> / Arc<dyn T> / Rc<dyn T> / &dyn T / Option<Box<dyn T>>;
    ('concrete', type) for a plain type behind a box; None otherwise."""
    while node is not None and node.type in ('reference_type', 'bounded_type'):
        node = node.child_by_field_name('type') or (node.named_children[0] if node.named_children else None)
    if node is None or node.type == 'dynamic_type':
        return ('dyn', base(node.child_by_field_name('trait'))) if node is not None else None
    if node.type != 'generic_type':
        return None
    args = type_args(node)
    if not args:
        return None
    if head(node) == 'Option':
        return held(args[0])
    if head(node) in BOXES:
        if args[0].type == 'dynamic_type':
            return 'dyn', base(args[0].child_by_field_name('trait'))
        if args[0].type in ('type_identifier', 'scoped_type_identifier'):
            return 'concrete', base(args[0])
        return held(args[0])
    return None


def list_held(node):
    """What a Vec holds: ('dyn', trait) for Vec<Box<dyn T>>, ('concrete', type) for Vec<T>, None otherwise."""
    if node is None or head(node) != 'Vec':
        return None
    args = type_args(node)
    if not args:
        return None
    inner = held(args[0])
    if inner:
        return inner
    if args[0].type in ('type_identifier', 'scoped_type_identifier'):
        return 'concrete', base(args[0])
    return None


def is_self_field(node, field=None):
    """self.<field> (possibly behind a reference)."""
    while node is not None and node.type in ('reference_type', 'reference_expression', 'parenthesized_expression'):
        node = node.child_by_field_name('value') or (node.named_children[0] if node.named_children else None)
    return node is not None and node.type == 'field_expression' and node.child_by_field_name('value') is not None \
        and node.child_by_field_name('value').type == 'self' \
        and (field is None or text(node.child_by_field_name('field')) == field)


def field_root(node):
    """The name of the field a chain starts from: self.<field>..., self.<field>.iter()..., or None."""
    while node is not None and node.type in ('reference_type', 'reference_expression', 'parenthesized_expression'):
        node = node.child_by_field_name('value') or (node.named_children[0] if node.named_children else None)
    if node is not None and node.type == 'call_expression':
        function = node.child_by_field_name('function')
        if function is not None and function.type == 'field_expression':
            return field_root(function.child_by_field_name('value'))
    if is_self_field(node):
        return text(node.child_by_field_name('field'))
    return None


def call_on(node, method):
    """A call <something>.<method>(...) where the method name is the one given."""
    return node is not None and node.type == 'call_expression' and node.child_by_field_name('function') is not None \
        and node.child_by_field_name('function').type == 'field_expression' \
        and text(node.child_by_field_name('function').child_by_field_name('field')) == method


def called(node):
    """The name a call is made by: Box::new -> new, self.x.borrow_mut() -> borrow_mut, f() -> f."""
    inner = node.child_by_field_name('function') if node is not None and node.type == 'call_expression' else None
    if inner is None:
        return ''
    if inner.type == 'field_expression':
        return text(inner.child_by_field_name('field'))
    if inner.type == 'scoped_identifier':
        return text(inner).split('::')[-1]
    return text(inner)


def called_on(node):
    """What a call goes on, the name of the method aside: self.x.borrow() -> self.x."""
    inner = node.child_by_field_name('function') if node is not None and node.type == 'call_expression' else None
    return inner.child_by_field_name('value') if inner is not None and inner.type == 'field_expression' else None


def dropped(node):
    """A call made as a line of its own: what it gives back goes nowhere."""
    return node is not None and node.parent is not None and node.parent.type == 'expression_statement'


WRAPS = {'Box', 'Rc', 'Arc', 'Some', 'Ok', 'Err', 'clone', 'to_owned', 'cloned', 'into', 'borrow', 'borrow_mut'}


def unwrapped(node):
    """The name a value keeps when the wrappers of the language are taken off it: Box::new(p) -> p, &p -> p, p.clone() -> p."""
    while node is not None:
        if node.type in ('reference_expression', 'parenthesized_expression'):
            node = node.child_by_field_name('value') or (node.named_children[0] if node.named_children else None)
            continue
        if node.type == 'call_expression':
            inner = node.child_by_field_name('function')
            if inner is None or (text(inner) not in WRAPS and called(node) not in WRAPS):
                return None
            args = node.child_by_field_name('arguments').named_children if node.child_by_field_name('arguments') else []
            # `Box::new(p)` keeps p in its brackets, `p.into()` keeps the object it goes on
            node = args[0] if args else (called_on(node) if inner.type == 'field_expression' else None)
            continue
        return text(node) if node.type == 'identifier' else None
    return None


def binds(node):
    """Every name a pattern of the grammar gives: `x`, `&x`, `mut x`, `(a, b)`."""
    return {text(one) for one in walk(node) if one.type == 'identifier'}


def closure_names(closure):
    """The names a closure is called with, through the patterns of the language."""
    params = closure.child_by_field_name('parameters')
    return binds(params) if params is not None else set()


def bare_type(node):
    """The type a declared answer names, under `Option`, `Result`, a box or a reference."""
    while node is not None and head(node) in ('Option', 'Result', 'Box', 'Arc', 'Rc'):
        args = type_args(node)
        node = args[0] if args else None
    word = head(node) if node is not None else ''
    return word if word and word not in PLAIN | CONTAINERS | MAPS else ''


def given_names(function):
    """The names a function is given by its caller."""
    return {one for one, _ in given_nodes(function.child_by_field_name('parameters'))}


def given_back(body):
    """The expressions a block gives back: every `return`, and the last line when that line is an answer."""
    out = []
    for one in walk(body):
        if one.type == 'return_expression':
            given = one.child_by_field_name('value') or (one.named_children[-1] if one.named_children else None)
            out.append(given if given is not None else one)  # `return x;` gives x, a bare `return;` gives nothing
    last = body.named_children[-1] if body.named_children else None
    if last is None:
        return out
    if last.type == 'expression_statement':  # a line without a semicolon is the answer of the block
        if last.named_children and last.end_byte == last.named_children[0].end_byte \
                and last.named_children[0].type != 'return_expression':
            out.append(last.named_children[0])
    elif last.type not in ('let_declaration', 'empty_body'):
        out.append(last)
    return out


def method_of(call):
    """(the name of the method, what it goes on, the values inside the brackets) of one call."""
    return called(call), called_on(call), (call.child_by_field_name('arguments').named_children
                                           if call.child_by_field_name('arguments') is not None else [])


def closure_params(closure):
    params = closure.child_by_field_name('parameters')
    return {text(one) for one in params.named_children if one.type == 'identifier'} if params is not None else set()


class StructInfo:
    def __init__(self, source, space, node):
        self.source, self.space = source, space
        self.fields = {}  # field name -> (type node, line of the declaration)
        self.placed = {}  # a tuple struct: the place in the brackets -> (type node, line)
        self.params = set()  # the names a generic type stands for
        self.bounds = {}  # generic parameter name -> set of bound trait words
        for one in node.named_children:
            if one.type == 'type_parameters':
                for param in one.named_children:
                    if param.type == 'type_parameter':
                        self.params.add(text(param.child_by_field_name('name')))
                        bounds = param.child_by_field_name('bounds')
                        if bounds is not None:
                            self.bounds[text(param.child_by_field_name('name'))] = {base(c) for c in bounds.named_children}
        body = node.child_by_field_name('body')
        if body is not None:
            if node.type == 'enum_variant':
                for place, one in enumerate(body.named_children):
                    self.placed[str(place)] = (one, one.start_point.row + 1)
                return
            if body.type == 'ordered_field_declaration_list':  # a tuple struct: `Foo(Bar)` keeps its parts by place
                for place, one in enumerate(body.named_children):
                    self.placed[str(place)] = (one, one.start_point.row + 1)
            for one in body.named_children:
                if one.type == 'field_declaration':
                    self.fields[text(one.child_by_field_name('name'))] = (one.child_by_field_name('type'), one.start_point.row + 1)
                elif one.type == 'ordered_field_declaration_list':
                    for place, two in enumerate(one.named_children):
                        if two.type == 'field_declaration':
                            self.placed[str(place)] = (two.child_by_field_name('type'), two.start_point.row + 1)


class ImplInfo:
    def __init__(self, source, space, node):
        self.source, self.space, self.node = source, space, node
        self.word = base(node.child_by_field_name('type'))
        self.record = None
        self.params = set()  # the generic names this block stands for
        for one in node.named_children:
            if one.type == 'type_parameters':
                for param in one.named_children:
                    if param.type == 'type_parameter':
                        self.params.add(text(param.child_by_field_name('name')))
        self.trait_word, self.trait_full, self.trait_key = '', None, ''
        body = node.child_by_field_name('body')
        self.functions = [one for one in body.named_children if one.type == 'function_item'] if body is not None else []


class TraitInfo:
    """The contract of one `trait`: the methods a type must write, and the ready ones of its own."""

    def __init__(self, language, source, space, node):
        self.language, self.source, self.space, self.node = language, source, space, node
        self.word = text(node.child_by_field_name('name'))
        self.full = language.at(source, self.word)
        self.kind = language.kinds.get(self.full, '')
        self.required, self.provided, self.types, self.consts = {}, {}, {}, []
        self.parents = []
        bounds = node.child_by_field_name('bounds')
        if bounds is not None:
            self.parents = [base(one) for one in bounds.named_children if one.type != 'lifetime']
        body = node.child_by_field_name('body')
        for one in body.named_children if body is not None else []:
            name = text(one.child_by_field_name('name'))
            if one.type == 'function_signature_item':
                self.required[name] = one
            elif one.type == 'function_item':
                self.provided[name] = one
            elif one.type == 'associated_type':
                self.types[name] = one
            elif one.type == 'const_item':
                self.consts.append(one)

    def line(self, method):
        one = self.required.get(method) or self.provided.get(method)
        return one.start_point.row + 1 if one is not None else 0


class RustSigns:
    """Collects the shapes of one Rust project, then joins them into groups."""

    def __init__(self, language):
        self.language = language
        self.structs, self.impls, self.statics, self.macros, self.functions = {}, [], [], [], []
        self.trait_impls = {}  # trait key -> set of records that implement it
        self.traits = {}  # trait record -> TraitInfo
        self.file_impls = {}  # source -> [ImplInfo] of that file
        self.record_impls = {}  # record -> [ImplInfo] of that type, written in several blocks
        self.patterns = patterns()
        self.resolved = {}  # (word, source, space) -> the project name behind it, remembered

    def join(self, records):
        Types(records)
        self.collect()
        self.wrappers()
        self.iterator()
        self.singleton()
        self.visitor()
        self.strategy()
        self.pipes()
        self.builder()
        self.state()
        for sign in self.patterns:
            for source in self.language.sources:
                sign.read(self, source)
            sign.join(self, self.language.records)
        one_name_per_class(list(self.language.records.values()))

    # ---- collecting ----

    def collect(self):
        for source in self.language.sources:
            self.visit(source, source.tree, source.space)

    def visit(self, source, node, space):
        for one in node.named_children:
            if test_marked(one):
                continue
            if one.type == 'struct_item':
                self.structs.setdefault(self.language.at(source, text(one.child_by_field_name('name'))), StructInfo(source, space, one))
            elif one.type == 'trait_item':
                info = TraitInfo(self.language, source, space, one)
                self.traits.setdefault(info.full, info)
            elif one.type == 'impl_item' and one.child_by_field_name('body') is not None:
                self.learn_impl(source, space, one)
            elif one.type == 'function_item':
                self.functions.append((source, space, one, None))
            elif one.type in ('static_item', 'const_item'):
                self.statics.append((source, space, one))
            elif one.type == 'macro_invocation':
                self.macros.append((source, space, one))
            elif one.type == 'mod_item' and one.child_by_field_name('body') is not None and not test_marked(one):
                self.visit(source, one.child_by_field_name('body'), space + '.' + text(one.child_by_field_name('name')))

    def resolve(self, word, source, space):
        """The project name behind a word. The whole tree is read before any sign runs, so a name, once found, stays found."""
        key = (word, source.rel if source is not None else '', space)
        if key not in self.resolved:
            self.resolved[key] = self.language.find(word, source, space)
        return self.resolved[key]

    def learn_impl(self, source, space, node):
        at = node.child_by_field_name
        info = ImplInfo(source, space, node)
        full = self.resolve(info.word, source, space) if info.word else None
        info.record = full if full in self.language.kinds and full.startswith(self.language.at(source) + '.') \
            else full if full in self.language.kinds else self.language.at(source, info.word.split('.')[-1])
        if at('trait') is not None:
            info.trait_word = base(at('trait'))
            info.trait_full = self.resolve(info.trait_word, source, space) or info.trait_word
            info.trait_key = info.trait_full if info.trait_full in self.language.kinds else info.trait_word.split('.')[-1]
            self.trait_impls.setdefault(info.trait_key, set()).add(info.record)
        self.impls.append(info)
        self.file_impls.setdefault(source, []).append(info)
        if info.record:
            self.record_impls.setdefault(info.record, []).append(info)
        for function in info.functions:
            self.functions.append((source, space, function, info.record))

    def trait_key(self, word, source, space):
        full = self.resolve(word, source, space) if word else None
        return full if full and full in self.language.kinds else word.split('.')[-1]

    def resolve_fn(self, word, source, space):
        """The full name of a function: module + name, when the module is known."""
        if not word:
            return None
        mod = self.resolve(word, source, space)
        if mod and mod in self.language.records and self.language.records[mod]['kind'] == 'module':
            return mod + '.' + word.split('.')[-1]
        return None

    def fn_full(self, source, node, record):
        return (record or self.language.at(source)) + '.' + text(node.child_by_field_name('name'))

    def body(self, function):
        return function.child_by_field_name('body')

    def own(self, function):
        """The name a function of an impl gives itself."""
        return text(function.child_by_field_name('name'))

    def self_kind(self, function):
        """How the function takes the object: 'self', '&self', '&mut self', or None for an associated function."""
        parameters = function.child_by_field_name('parameters')
        for one in parameters.named_children if parameters is not None else []:
            if one.type == 'self_parameter':
                return text(one).replace(' ', '')
        return None

    def is_ctor(self, function):
        """A function that makes the object of its own impl: `fn new(...) -> Self`."""
        if self.self_kind(function) is not None:
            return False
        name = self.own(function)
        if name in ('new', 'default', 'from', 'into'):
            return True
        return_type = function.child_by_field_name('return_type')
        return return_type is not None and base(return_type) in ('Self', 'Self ::')

    def parameters(self, function):
        """{name: type node} of the values a function takes."""
        return dict(given_nodes(function.child_by_field_name('parameters')))

    def impls_of(self, record):
        """Every impl block written for a record of this project."""
        return [one for one in self.impls if one.record == record]

    def contract(self, word, source, space):
        """The trait of this project a written word names, or None."""
        full = self.resolve(word, source, space) if word else None
        if full and full in self.traits:
            return self.traits[full]
        if full and full in self.language.kinds and self.language.kinds[full] == 'interface':
            return self.traits.get(full)
        return None

    def below(self, trait_full):
        """The records of this project that answer for a trait, through its own parents."""
        keys = [one.trait_key for one in self.impls if one.trait_full == trait_full or one.trait_word == trait_full]
        found = set()
        for key in set(keys):
            found |= set(self.trait_impls.get(key, ()))
        return {one for one in found if one in self.language.records}

    def maker(self, node, source, space):
        """The type a value is known to make: `Foo { .. }`, a unit `Foo`, `Foo::new(..)`, or a call of a
        function this project declares to give that very type back (`Foo::build(..) -> Foo`)."""
        if node is None:
            return None
        if node.type == 'struct_expression':
            return head(node.child_by_field_name('name'))
        if node.type == 'macro_invocation':
            inner = node.child_by_field_name('body')
            for one in inner.named_children if inner is not None else []:
                word = self.maker(one, source, space)
                if word:
                    return word
            return None
        if node.type in ('reference_expression', 'parenthesized_expression'):
            return self.maker(node.child_by_field_name('value'), source, space)
        if node.type in ('identifier', 'type_identifier'):
            word = text(node)
            return word if word[:1].isupper() and word not in PLAIN | CONTAINERS | MAPS else None
        if node.type != 'call_expression':
            return None
        inner = node.child_by_field_name('function')
        args = node.child_by_field_name('arguments').named_children if node.child_by_field_name('arguments') else []
        if inner is None:
            return None
        parts = text(inner).split('::') if inner.type in ('scoped_identifier', 'field_expression') else [text(inner)]
        if len(parts) > 1 and parts[-1] in ('new', 'default'):
            if parts[0] in BOXES:
                return self.maker(args[0] if args else None, source, space)
            return parts[0]
        return self.declared(parts, source, space)

    def declared(self, parts, source, space):
        """`Foo::build(..)` names the made type when the project declares that function to give `Foo` back."""
        method = parts[-1]
        if len(parts) > 1:
            full = self.resolve(parts[0], source, space) or parts[0]
            owners = [one for one in self.record_impls if one == full or one.split('.')[-1] == parts[0]]
        else:
            owners = list(self.record_impls)
            for _s, _p, function, _r in self.functions:
                if self.own(function) == method:
                    word = self.answer(function, None, source, space)
                    if word:
                        return word
        for record in owners:
            for impl in self.record_impls.get(record, ()):
                for function in impl.functions:
                    if self.own(function) != method:
                        continue
                    word = self.answer(function, record, source, space)
                    if word:
                        return word
        return None

    def answer(self, function, record, source, space):
        """The type a function of this project gives back, `Self` read as its own type."""
        declared = function.child_by_field_name('return_type')
        word = bare_type(declared)
        if not word:
            return ''
        if word == 'Self' and record is not None:
            return record.split('.')[-1]
        if record is None:
            return word
        return word if word == record.split('.')[-1] else ''

    # ---- facts shared by the signs of the folder signs/rust ----

    def class_of(self, record):
        """Whether a record is a type of this project: an impl written for `()` names no class."""
        return self.language.records.get(record, {}).get('kind') == 'class'

    def works(self, record):
        """Whether a type of this project writes methods of its own: a value that only holds data does not."""
        for impl in self.record_impls.get(record, ()):
            if impl.trait_word:
                continue
            if any(self.self_kind(one) is not None for one in impl.functions):
                return True
        return False

    def foreign(self, word, source, space):
        """Whether a type word names a thing of a library: not declared in this project, yet named in its imports."""
        if not word:
            return False
        full = self.resolve(word, source, space)
        if full and (full in self.language.kinds or full in self.language.records):
            return False
        last = word.split('.')[-1]
        if last in PLAIN or last in CONTAINERS or last in MAPS or last in LAZY or last in BOXES:
            return False
        return True

    def home_record(self, source, record):
        return self.language.records.get(record or self.language.at(source))

    def matches_trait(self, held, impl, struct, source, space):
        """A field holds the trait of the impl: dyn, a plain type that implements it, or a bound of a generic."""
        kind, word = held
        if kind == 'dyn':
            return self.trait_key(word, source, space) == impl.trait_key
        if kind == 'concrete':
            full = self.resolve(word, source, space)
            return bool(full and impl.trait_full in self.language.records.get(full, {}).get('impl', ()))
        return False

    def held_of(self, struct, field, impl, source, space):
        """The (kind, word) a field holds for this impl, or None; a generic field counts by its bound."""
        if field not in struct.fields:
            return None
        node = struct.fields[field][0]
        if node.type in ('type_identifier', 'scoped_type_identifier'):
            word = base(node)
            if word in struct.bounds:
                return ('dyn', impl.trait_word) if impl.trait_word in struct.bounds[word] else None
            return 'concrete', word
        return held(node)

    # ---- wrappers: decorator, proxy, chain of responsibility, composite ----

    def wrappers(self):
        for impl in self.impls:
            if not impl.trait_word or impl.trait_key in EVERYDAY:
                continue
            struct = self.structs.get(impl.record)
            if struct is None or impl.record not in self.language.records:
                continue
            ways = []  # (kind, field, line), one per method that passes its own call on
            for function in impl.functions:
                own = text(function.child_by_field_name('name'))
                aliases = {}
                for one in walk(function):
                    if one.type == 'let_condition' and one.child_by_field_name('pattern') is not None \
                            and one.child_by_field_name('pattern').type == 'tuple_struct_pattern' \
                            and text(one.child_by_field_name('pattern').child_by_field_name('type')) in ('Some', 'Ok'):
                        type_child = one.child_by_field_name('pattern').child_by_field_name('type')
                        binders = [c for c in one.child_by_field_name('pattern').named_children if c.type == 'identifier'
                                   and c.start_byte != type_child.start_byte]
                        root = field_root(one.child_by_field_name('value'))
                        if binders and root:
                            aliases[text(binders[0])] = root
                for one in walk(function):
                    if not (one.type == 'call_expression' and one.child_by_field_name('function') is not None
                            and one.child_by_field_name('function').type == 'field_expression'):
                        continue
                    chain = one.child_by_field_name('function')
                    inner = chain.child_by_field_name('value')
                    if text(chain.child_by_field_name('field')) != own:
                        continue
                    if is_self_field(inner):
                        field = text(inner.child_by_field_name('field'))
                    elif inner is not None and inner.type == 'identifier' and text(inner) in aliases:
                        field = aliases[text(inner)]
                    else:
                        continue
                    held = self.held_of(struct, field, impl, impl.source, impl.space)
                    if not held or not self.matches_trait(held, impl, struct, impl.source, impl.space):
                        continue
                    ways.append((self.way_of(function, one, field), field, one.start_point.row + 1))
                    break
            if len({field for _, field, _ in ways}) == 1:  # two fields: a node with two sides, not a wrapper
                kind = next(one for one in ('decorator', 'proxy', 'chain_of_responsibility') if one in {way for way, _, _ in ways})
                add(self.language.records[impl.record], kind, impl.trait_full, impl.source.rel, ways[0][2], [impl.record])
            self.composite(impl, struct)

    def way_of(self, function, call, field):
        """Always passes the call on: decorator. Creates the object when first needed, or lets the call through
        only on a condition: proxy. Does the work itself on some way and passes it on otherwise: chain."""
        body = function.child_by_field_name('body')
        if body is None:
            return 'decorator'
        for one in walk(body):
            if one.type == 'assignment_expression' and is_self_field(one.child_by_field_name('left'), field):
                return 'proxy'  # the object is made inside, when first needed
        up = call.parent
        while up is not None and up != body:
            if up.type == 'if_expression':
                condition = up.child_by_field_name('condition')
                if condition is not None and any(is_self_field(x, field) for x in walk(condition)):
                    return 'chain_of_responsibility'  # if let Some(next) = &self.next
                other = up.child_by_field_name('alternative')
                if other is not None and any(x.type == 'return_statement' for x in walk(up.child_by_field_name('consequence'))) \
                        or other is not None and any(x.type == 'return_statement' for x in walk(other)):
                    return 'chain_of_responsibility'  # one way works itself, the other passes on
                return 'proxy'
            if up.type == 'match_expression':
                scrutinee = up.child_by_field_name('condition')
                return 'chain_of_responsibility' if scrutinee is not None and any(is_self_field(x, field) for x in walk(scrutinee)) else 'proxy'
            up = up.parent
        return 'decorator'

    def composite(self, impl, struct):
        for field, (node, _) in struct.fields.items():
            held = list_held(node)
            if not held or not self.matches_trait(held, impl, struct, impl.source, impl.space):
                continue
            if len(self.trait_impls.get(impl.trait_key, ())) < 2:
                continue  # one holder of a list is a list, not a group: another type must act through the trait
            for function in impl.functions:
                own = text(function.child_by_field_name('name'))
                for one in walk(function):
                    if one.type == 'for_expression' and field_root(one.child_by_field_name('value')) == field:
                        part = text(one.child_by_field_name('pattern'))
                        if any(call_on(x, own) and x.child_by_field_name('function').child_by_field_name('value').type == 'identifier'
                               and text(x.child_by_field_name('function').child_by_field_name('value')) == part
                               for x in walk(one.child_by_field_name('body'))):
                            add(self.language.records[impl.record], 'composite', impl.trait_full, impl.source.rel,
                                one.start_point.row + 1, [impl.record])
                            return
                    if one.type == 'call_expression' and call_on(one, 'for_each') \
                            and field_root(one.child_by_field_name('function').child_by_field_name('value')) == field:
                        args = one.child_by_field_name('arguments').named_children
                        if args and args[0].type == 'closure_expression' and any(
                                call_on(x, own) and x.child_by_field_name('function').child_by_field_name('value').type == 'identifier'
                                and text(x.child_by_field_name('function').child_by_field_name('value')) in closure_params(args[0])
                                for x in walk(args[0].child_by_field_name('body'))):
                            add(self.language.records[impl.record], 'composite', impl.trait_full, impl.source.rel,
                                one.start_point.row + 1, [impl.record])
                            return

    # ---- iterator ----

    def iterator(self):
        for impl in self.impls:
            if impl.trait_word.split('.')[-1] not in ('Iterator', 'IntoIterator'):
                continue
            struct = self.structs.get(impl.record)
            if struct is None or impl.record not in self.language.records:
                continue
            for function in impl.functions:
                name = text(function.child_by_field_name('name'))
                if name == 'next' and impl.trait_word.split('.')[-1] == 'Iterator':
                    for one in walk(function):
                        if call_on(one, 'pop') or call_on(one, 'next') or call_on(one, 'drain'):
                            inner = one.child_by_field_name('function').child_by_field_name('value')
                            if is_self_field(inner) and text(inner.child_by_field_name('field')) in struct.fields:
                                node = struct.fields[text(inner.child_by_field_name('field'))][0]
                                if head(node) == 'Vec' or head(node).endswith('IntoIter'):
                                    add(self.language.records[impl.record], 'iterator', impl.trait_full, impl.source.rel,
                                        function.start_point.row + 1, [impl.record])
                                    break
                if name == 'into_iter' and impl.trait_word.split('.')[-1] == 'IntoIterator':
                    for one in walk(function):
                        if call_on(one, 'into_iter'):
                            inner = one.child_by_field_name('function').child_by_field_name('value')
                            if is_self_field(inner) and text(inner.child_by_field_name('field')) in struct.fields \
                                    and head(struct.fields[text(inner.child_by_field_name('field'))][0]) == 'Vec':
                                add(self.language.records[impl.record], 'iterator', impl.trait_full, impl.source.rel,
                                    function.start_point.row + 1, [impl.record])
                                break

    # ---- singleton ----

    def singleton(self):
        for source, space, node in self.statics:
            kind = head(node.child_by_field_name('type'))
            if kind not in ('OnceLock', 'OnceCell', 'LazyLock'):
                continue
            args = type_args(node.child_by_field_name('type'))
            if args:
                self.singleton_of(source, space, node, text(node.child_by_field_name('name')), base(args[0]))
        for source, space, node in self.macros:
            if base(node.child_by_field_name('macro')).split('.')[-1] != 'lazy_static':
                continue
            for match in re.finditer(r"static\s+([A-Za-z_]\w*)\s*:\s*(?:&'static\s+)?([A-Za-z_][\w:]*)", text(node)):
                self.singleton_of(source, space, node, match.group(1), match.group(2))

    def singleton_of(self, source, space, node, name, word):
        full = self.resolve(word, source, space)
        if not full or full not in self.language.kinds or full not in self.language.records:
            return

        def given(function):
            body = function.child_by_field_name('body')
            if body is None or not any(x.type == 'identifier' and text(x) == name for x in walk(body)):
                return False
            if any(call_on(x, m) and x.child_by_field_name('function').child_by_field_name('value').type == 'identifier'
                   and text(x.child_by_field_name('function').child_by_field_name('value')) == name
                   for x in walk(body) for m in ('get_or_init', 'get_or_insert', 'get')):
                return True
            return any(x.type == 'unary_expression' and text(x.child_by_field_name('operator')) == '*'
                       and x.named_children and x.named_children[0].type == 'identifier' and text(x.named_children[0]) == name
                       for x in walk(body))

        holders = [function for _, _, function, _ in self.functions if given(function)]
        if len(holders) == 1:
            add(self.language.records[full], 'singleton', full, source.rel, node.start_point.row + 1, [full])

    # ---- visitor ----

    def visitor(self):
        for impl in self.impls:
            if impl.record not in self.language.records:
                continue
            for function in impl.functions:
                if text(function.child_by_field_name('name')) != 'accept':
                    continue
                params = [one for one in function.child_by_field_name('parameters').named_children if one.type == 'parameter']
                if not params:
                    continue
                visitor = text(params[0].child_by_field_name('pattern'))
                kind = params[0].child_by_field_name('type')
                word = ''
                if kind is not None and kind.type == 'reference_type' and kind.child_by_field_name('type') is not None \
                        and kind.child_by_field_name('type').type == 'dynamic_type':
                    word = base(kind.child_by_field_name('type').child_by_field_name('trait'))
                elif kind is not None:
                    word = base(kind)
                name = self.resolve(word, impl.source, impl.space) if word else None
                for one in walk(function):
                    if one.type == 'call_expression' and one.child_by_field_name('function') is not None \
                            and one.child_by_field_name('function').type == 'field_expression' \
                            and one.child_by_field_name('function').child_by_field_name('value').type == 'identifier' \
                            and text(one.child_by_field_name('function').child_by_field_name('value')) == visitor \
                            and re.match(r'visit(_|[A-Z])', text(one.child_by_field_name('function').child_by_field_name('field'))) \
                            and one.child_by_field_name('arguments').named_children \
                            and one.child_by_field_name('arguments').named_children[0].type == 'self':
                        add(self.language.records[impl.record], 'visitor', name or impl.record, impl.source.rel,
                            one.start_point.row + 1, [impl.record])
                        break

    # ---- strategy ----

    def strategy(self):
        for source, space, node in self.statics:
            if node.type not in ('static_item', 'const_item'):
                continue
            value = node.child_by_field_name('value')
            while value is not None and value.type in ('reference_expression', 'parenthesized_expression'):
                value = value.named_children[0] if value.named_children else None
            if value is None or value.type != 'array_expression':
                continue
            pairs = [one for one in value.named_children if one.type == 'tuple_expression']
            if len(pairs) < 3 or not all(len(one.named_children) == 2 and one.named_children[0].type in LITERALS
                                         and one.named_children[1].type in ('identifier', 'scoped_identifier') for one in pairs):
                continue
            parts = {self.resolve_fn(base(one.named_children[1]), source, space) for one in pairs} - {None}
            if len(parts) < 3:
                continue
            name = text(node.child_by_field_name('name'))
            for src, _, function, _ in self.functions:
                body = function.child_by_field_name('body')
                if body is None or not any(x.type == 'identifier' and text(x) == name for x in walk(body)):
                    continue
                for one in walk(body):
                    if one.type == 'call_expression' and one.child_by_field_name('function') is not None \
                            and one.child_by_field_name('function').type == 'parenthesized_expression' \
                            and one.child_by_field_name('function').named_children \
                            and one.child_by_field_name('function').named_children[0].type == 'field_expression' \
                            and text(one.child_by_field_name('function').named_children[0].child_by_field_name('field')) == '1':
                        home = self.home_record(src, None)
                        if home is not None:
                            add(home, 'strategy', self.language.at(source) + '.' + name, src.rel,
                                one.start_point.row + 1, parts)
                        break
                else:
                    continue
                break
        builders = []
        for source, space, function, record in self.functions:
            body = function.child_by_field_name('body')
            if body is None:
                continue
            inserts = {}
            for one in walk(body):
                if call_on(one, 'insert'):
                    var = one.child_by_field_name('function').child_by_field_name('value')
                    args = one.child_by_field_name('arguments').named_children
                    if var.type == 'identifier' and len(args) > 1 and args[1].type in ('identifier', 'scoped_identifier'):
                        inserts.setdefault(text(var), set()).add(self.resolve_fn(base(args[1]), source, space))
            for parts in inserts.values():
                if len(parts - {None}) >= 3:
                    builders.append((self.fn_full(source, function, record), parts - {None}))
        for full, parts in builders:
            for src, _, function, record in self.functions:
                body = function.child_by_field_name('body')
                if body is None or not any(call_on(x, 'get') for x in walk(body)):
                    continue
                if any(x.type == 'closure_expression' and any(
                        y.type == 'call_expression' and y.child_by_field_name('function').type == 'identifier'
                        and text(y.child_by_field_name('function')) in closure_params(x)
                        and y.child_by_field_name('arguments').named_children
                        for y in walk(x.child_by_field_name('body') or x))
                       for x in walk(body)):
                    home = self.home_record(src, record)
                    if home is not None:
                        add(home, 'strategy', full, src.rel, function.start_point.row + 1, parts)
                    break

    # ---- pipes and filters ----

    def pipes(self):
        for source, space, function, record in self.functions:
            body = function.child_by_field_name('body')
            if body is None:
                continue
            home = self.home_record(source, record)
            if home is None:
                continue
            own = self.fn_full(source, function, record)
            for steps in self.assignment_chains(body, source, space).values():
                parts = {step for step in steps if step and step != own}
                if len(parts) >= 3:
                    add(home, 'pipes_and_filters', own, source.rel, body.start_point.row + 1, parts)
                    break
            else:
                parts = {self.resolve_fn(step, source, space) for step in self.map_chain(body)} - {None, own}
                if len(parts) >= 3:
                    add(home, 'pipes_and_filters', own, source.rel, body.start_point.row + 1, parts)

    def assignment_chains(self, body, source, space):
        """{variable: [functions]} of `data = f(data)`, then `data = g(data)`, in the order they appear."""
        chains = {}

        def through(call, var):
            if call is None or call.type != 'call_expression':
                return []
            args = call.child_by_field_name('arguments').named_children if call.child_by_field_name('arguments') else []
            inner = [one for one in args if one.type == 'call_expression' and through(one, var)]
            if not (inner or any(one.type == 'identifier' and text(one) == var for one in args)):
                return []
            return (through(inner[0], var) if inner else []) + [call]

        for one in walk(body):
            target, value = None, None
            if one.type == 'assignment_expression':
                target = one.child_by_field_name('left')
                value = one.child_by_field_name('right')
            elif one.type == 'let_declaration':
                pattern = one.child_by_field_name('pattern')
                if pattern is not None and pattern.type == 'identifier':
                    target, value = pattern, one.child_by_field_name('value')
            if target is None or target.type != 'identifier' or value is None or value.type != 'call_expression':
                continue
            for step in through(value, text(target)):
                function = step.child_by_field_name('function')
                if function.type in ('identifier', 'scoped_identifier'):
                    chains.setdefault(text(target), []).append(self.resolve_fn(base(function), source, space))
        return {var: list(dict.fromkeys(steps)) for var, steps in chains.items() if len(set(steps)) >= 2}

    def map_chain(self, body):
        """Function names of `.map(|s| f(s)).map(|s| g(s))...`, from the innermost outward."""
        found = []
        for one in walk(body):
            if one.type != 'call_expression' or not call_on(one, 'map'):
                continue
            chain, current = [], one
            while current is not None and current.type == 'call_expression' and call_on(current, 'map'):
                args = current.child_by_field_name('arguments').named_children
                if args and args[0].type == 'closure_expression':
                    body_of = args[0].child_by_field_name('body')
                    if body_of is not None and body_of.type == 'call_expression' \
                            and body_of.child_by_field_name('function').type == 'identifier' \
                            and body_of.child_by_field_name('arguments').named_children \
                            and body_of.child_by_field_name('arguments').named_children[0].type == 'identifier' \
                            and text(body_of.child_by_field_name('arguments').named_children[0]) in closure_params(args[0]):
                        chain.append(text(body_of.child_by_field_name('function')))
                current = current.child_by_field_name('function').child_by_field_name('value')
            found.extend(reversed(chain))
        return found

    # ---- builder ----

    def builder(self):
        for impl in self.impls:
            if impl.trait_word:
                continue
            struct = self.structs.get(impl.record)
            if struct is None or impl.record not in self.language.records:
                continue
            setters = []
            for function in impl.functions:
                self_parameter = next((one for one in function.child_by_field_name('parameters').named_children
                                       if one.type == 'self_parameter'), None)
                if self_parameter is None or any(one.type == 'reference_type' for one in self_parameter.named_children):
                    continue  # by value only: `mut self`, not `&mut self`
                if text(function.child_by_field_name('return_type')) != 'Self':
                    continue
                if any(one.type == 'assignment_expression' and is_self_field(one.child_by_field_name('left')) \
                        and text(one.child_by_field_name('left').child_by_field_name('field')) in struct.fields
                       for one in walk(function)):
                    setters.append(function)
            if len(setters) < 3:
                continue
            for function in impl.functions:
                return_type = function.child_by_field_name('return_type')
                made = self.resolve(base(return_type), impl.source, impl.space) if return_type is not None else None
                if not made or made == impl.record or made not in self.language.kinds:
                    continue
                if any((one.type == 'struct_expression' and self.resolve(base(one.child_by_field_name('name')),
                          impl.source, impl.space) == made)
                       or (one.type == 'call_expression' and one.child_by_field_name('function') is not None
                           and one.child_by_field_name('function').type == 'scoped_identifier'
                           and text(one.child_by_field_name('function')).endswith('::new')
                           and self.resolve(base(one.child_by_field_name('function')).split('.')[0],
                                                  impl.source, impl.space) == made)
                       for one in walk(function)):
                    add(self.language.records[impl.record], 'builder', impl.record, impl.source.rel,
                        function.start_point.row + 1, {impl.record, made})
                    break

    # ---- state ----

    def state(self):
        for record_name, struct in self.structs.items():
            if record_name not in self.language.records:
                continue
            for field, (node, line) in struct.fields.items():
                h = held(node)
                if not h or h[0] != 'dyn':
                    continue
                key = self.trait_key(h[1], struct.source, struct.space)
                implementers = self.trait_impls.get(key, set())
                if len(implementers) >= 3 and self.nexts_one_of(key, h[1]):
                    name = self.resolve(h[1], struct.source, struct.space) or h[1]
                    add(self.language.records[record_name], 'state', name, struct.source.rel, line, implementers)
                    break

    def nexts_one_of(self, key, word):
        """One of the types of the trait returns or sets the next one: Box<dyn State> or Box::new(...)."""
        for impl in self.impls:
            if impl.trait_key != key:
                continue
            for function in impl.functions:
                return_type = function.child_by_field_name('return_type')
                if return_type is not None:
                    h = held(return_type)
                    if h and h[0] == 'dyn' and h[1].split('.')[-1] == word.split('.')[-1]:
                        return True
                if any(one.type == 'call_expression' and one.child_by_field_name('function') is not None
                       and one.child_by_field_name('function').type == 'scoped_identifier'
                       and text(one.child_by_field_name('function')).endswith('::new')
                       and base(one.child_by_field_name('function')).split('.')[0] == 'Box'
                       for one in walk(function)) and any(
                        one.type == 'assignment_expression' and is_self_field(one.child_by_field_name('left'))
                        for one in walk(function)):
                    return True
        return False
