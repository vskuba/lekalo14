"""Null object: a type that answers for a contract of this project and does nothing in every method of it.

The trait demands one or more methods; another type of the project writes the same demand with work. This type writes
ALL the methods it inherits, and each of them does nothing: an empty body, or one answer of a neutral value — nothing,
false, 0, empty text, an empty collection, itself. None of these: a method that gives back what it was given (that is
work), a method that throws, a type whose parent works on its own. A stub of a test is none too: the reader of the
language does not look into `tests`, `benches` or a `#[cfg(test)] mod` at all, so no code of them reaches this sign.
"""
from ...trees.rust_signs import (EVERYDAY, add, given_back, method_of, text, walk)

NEUTRAL_TEXT = {'""', 'r#""#', "''", "'\\0'"}
CALLS = {'new', 'default', 'Default::default'}
# code that only stands in for a real thing: the reader skips `tests`, `benches` and `examples` by folder,
# and a fuzz target or a bench harness is the same kind of stub written in another place
STUBS = ('fuzz', 'fuzz_targets', 'stress-test', 'tests-build', 'tests-integration', 'dev')


def hands_self_over(function):
    """`fn into_thing(self) -> Thing { self }`: the object is passed on unchanged, that is a conversion."""
    takes = ''
    parameters = function.child_by_field_name('parameters')
    for one in parameters.named_children if parameters is not None else []:
        if one.type == 'self_parameter':
            takes = text(one).replace(' ', '')
    if takes != 'self':
        return False
    body = function.child_by_field_name('body')
    answers = given_back(body) if body is not None else []
    return len(answers) == 1 and text(answers[0]) in ('self', 'Self')


def returns_neutral(function):
    """The body gives a value back, it is not only an empty hook."""
    body = function.child_by_field_name('body')
    return body is not None and bool(given_back(body))


def neutral(function):
    """An empty body, or one line that gives back a neutral value."""
    body = function.child_by_field_name('body')
    if body is None:
        return False
    for one in walk(body):
        if one.type == 'macro_invocation' and text(one.child_by_field_name('macro')) in ('panic', 'todo', 'unimplemented'):
            return False
    lines = [one for one in body.named_children if one.type not in ('use_declaration', 'attribute_item')]
    if not lines:
        return True  # an empty body does nothing
    if len(lines) > 1:
        return False
    answers = given_back(body)
    if len(answers) != 1:
        return False
    return quiet(answers[0])


def quiet(node):
    """The value itself: none, nothing, false, zero, empty text or collection, or the object of its own class."""
    if node is None:
        return True
    if node.type in ('unit_expression', 'nil_pattern'):
        return True
    if node.type == 'boolean_literal':
        return text(node) == 'false'
    if node.type in ('integer_literal', 'float_literal'):
        return text(node).rstrip('0123456789.eE+-') in ('', 'u', 'i', 'f') and text(node)[0] == '0' or text(node) in ('0', '0.0')
    if node.type == 'string_literal':
        return text(node) in NEUTRAL_TEXT
    if node.type in ('array_expression', 'tuple_expression'):
        return not node.named_children
    if node.type in ('self',) or text(node) in ('self', 'Self'):
        return True
    if node.type == 'identifier':
        return text(node) in ('None', 'false')
    if node.type == 'call_expression':
        word, receiver, args = method_of(node)
        if word in ('ok', 'Some'):
            return quiet(args[0]) if args else True
        if word in CALLS and (receiver is None or (receiver.type == 'identifier' and text(receiver) == 'Default')):
            root = node.child_by_field_name('function')
            first = text(root).split('::')[0] if root is not None and root.type == 'scoped_identifier' else ''
            return first in ('Default', 'Vec', 'String', 'HashMap') or bool(args) is False and first.endswith('Self')
        if word == 'new' and receiver is None:
            root = node.child_by_field_name('function')
            return text(root) in ('Vec', 'String', 'Default')
        return False
    if node.type in ('reference_expression', 'parenthesized_expression'):
        return quiet(node.child_by_field_name('value'))
    if node.type == 'macro_invocation':
        word = text(node.child_by_field_name('macro'))
        if word not in ('vec', 'HashMap', 'BTreeMap'):
            return False
        inner = node.child_by_field_name('body')
        return inner is None or not [one for one in inner.named_children if one.type != ','.strip()]
    return False


def works(function):
    """A body that does something: not empty, not only a neutral answer."""
    return not neutral(function)


class NullObjectSign:
    def __init__(self):
        self.empty = {}  # record -> [trait, file, line, [methods]]
        self.written = {}  # trait -> {record: {method: whether it works}}
        self.tests = set()  # records whose methods stand in a test module

    # ---- read: one file at a time ----

    def read(self, signs, source):
        for impl in signs.file_impls.get(source, []):
            if not impl.trait_full or not signs.class_of(impl.record):
                continue  # a method written for `()` or a whole module names no object of its own
            info = signs.traits.get(impl.trait_full)
            if info is None or impl.trait_word in EVERYDAY:
                continue  # a contract every type may have is no contract; one that demands nothing has no null answer
            written = {signs.own(one): one for one in impl.functions}
            self.written.setdefault(impl.trait_full, {}).setdefault(
                impl.record, {one: works(two) for one, two in written.items() if one in info.required})
            if any(two for two in self.written[impl.trait_full][impl.record].values()):
                continue  # this type works: it is not the empty one
            if not all(one in written for one in info.required):
                continue  # it leaves a demanded method to someone else
            if any(part in STUBS for part in source.rel.split('/')[:-1]):
                continue  # a stub of a bench or a fuzz target stands in for a missing object, it is no pattern
            if not any(returns_neutral(two) for one, two in written.items() if one in info.required):
                continue  # every body is an empty hook of the parent: a stub, not an empty object
            if any(hands_self_over(two) for one, two in written.items() if one in info.required):
                continue  # one method only passes the object on: a conversion, not an empty answer
            line = min((two.start_point.row + 1) for two in impl.functions if signs.own(two) in info.required)
            here = self.empty.get(impl.record)
            if here is None or line < here[2]:
                self.empty[impl.record] = [impl.trait_full, impl.source.rel, line, sorted(info.required)]

    # ---- join: all files are known ----

    def join(self, signs, records):
        for record, (trait_full, rel, line, methods) in self.empty.items():
            if record not in records:
                continue
            if not self.sibling_works(signs, trait_full, record, methods):
                continue  # nobody does the work this type stays away from
            if self.parent_works(signs, trait_full):
                continue  # the contract itself carries work: the type only switches one step off
            add(records[record], 'null_object', trait_full, rel, line, [trait_full, record])

    def sibling_works(self, signs, trait_full, record, methods):
        for other, done in self.written.get(trait_full, {}).items():
            if other == record:
                continue
            if self.records_of(signs, other) and any(done.get(one) for one in methods):
                return True
        return False

    def records_of(self, signs, record):
        return record in signs.language.records and signs.language.records[record]['kind'] == 'class'

    def parent_works(self, signs, trait_full):
        """A ready method of the contract, or of a contract above it, that does something."""
        info = signs.traits.get(trait_full)
        if info is None:
            return False
        seen, queue = set(), [trait_full]
        while queue:
            one = signs.traits.get(queue.pop())
            if one is None or one.full in seen:
                continue
            seen.add(one.full)
            for method, node in one.provided.items():
                if works(node) and not self.delegates(node, one):
                    return True
            queue += [signs.language.find(word, one.source, one.space) or word for word in one.parents]
        return False

    def delegates(self, node, info):
        """A ready method of a trait works for itself only when it never asks the methods the trait demands:
        in Rust such a method can only build on them, since a trait has no state of its own."""
        for one in walk(node):
            if one.type != 'call_expression':
                continue
            receiver = method_of(one)[1]
            if receiver is not None and receiver.type == 'self' and method_of(one)[0] in info.required:
                return True
        return False


