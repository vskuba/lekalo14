"""Null object: a type that answers for a contract of this project and does nothing in every method of it.

The trait demands one or more methods; another type of the project writes the same demand with work. This type writes
ALL the methods it inherits, and each of them does nothing: an empty body, or one answer of a neutral value — nothing,
false, 0, empty text, an empty collection. None of these: a method that gives back what it was given (that is work), a
method that hands the object over (the type itself, in any form, is an answer, not a nothing), a method that throws, a
type whose parent works on its own. Code marked out by `#[cfg(test)]` is a stub of a test, not a pattern.
"""
from ...trees.rust_signs import (EVERYDAY, add, given_back, head, method_of, text, walk)

NEUTRAL_TEXT = {'""', 'r#""#', "''", "'\\0'"}
CALLS = {'new', 'default'}   # `new` and `default` are the constructor convention of the language



def class_of(signs, record):
    """Whether a record is a type of this project: an impl written for `()` names no class."""
    return signs.language.records.get(record, {}).get('kind') == 'class'


def empty_of(struct):
    """Whether the type carries no data: no named field, and nothing behind the brackets but `()`."""
    if struct.fields:
        return False
    return all(head(node) == '' for _place, (node, _line) in struct.placed.items())  # `struct No(());` holds nothing


def marked_out(node):
    """Code the compiler only builds for tests: the attribute `#[cfg(test)]` written above the item, or above its holder."""
    one = node
    while one is not None:
        before = one.prev_named_sibling
        while before is not None and before.type == 'attribute_item':
            if '#[cfg' in text(before) and 'test' in text(before):
                return True
            before = before.prev_named_sibling
        one = one.parent
    return False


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
    """A neutral answer: nothing, none, false, zero, empty text, an empty collection of the language.

    `self` in any shape — `self`, `&self`, `Some(self)`, a bare `Self` — is an ANSWER of its own: the object hands
    itself over, which is work, not the nothing the pattern lives on.
    """
    if node is None:
        return True
    if node.type in ('unit_expression', 'nil_pattern'):
        return True
    if node.type == 'boolean_literal':
        return text(node) == 'false'
    if node.type in ('integer_literal', 'float_literal'):
        return text(node)[:1] == '0'
    if node.type == 'string_literal':
        return text(node) in NEUTRAL_TEXT
    if node.type in ('array_expression', 'tuple_expression'):
        return not node.named_children
    if node.type == 'identifier':
        return text(node) in ('None', 'false')
    if node.type == 'call_expression':
        word, _receiver, args = method_of(node)
        if word in ('ok', 'Ok', 'Some'):
            return quiet(args[0]) if args else True
        if word in CALLS:
            inner = node.child_by_field_name('function')
            first = text(inner).split('::')[0] if inner is not None and inner.type == 'scoped_identifier' else text(inner)
            return first in ('Default', 'Vec', 'String', 'HashMap', 'Self')
        return False
    if node.type in ('reference_expression', 'parenthesized_expression'):
        return quiet(node.child_by_field_name('value') or (node.named_children[0] if node.named_children else None))
    if node.type == 'macro_invocation':
        if text(node.child_by_field_name('macro')) not in ('vec', 'HashMap', 'BTreeMap'):
            return False
        inner = node.child_by_field_name('body')
        return inner is None or not inner.named_children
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
            if not impl.trait_full or not class_of(signs, impl.record):
                continue  # a method written for `()` or a whole module names no object of its own
            info = signs.traits.get(impl.trait_full)
            if info is None or impl.trait_word in EVERYDAY:
                continue  # a contract every type may have is no contract; one that demands nothing has no null answer
            struct = signs.structs.get(impl.record)
            if struct is None:
                continue
            written = {signs.own(one): one for one in impl.functions}
            self.written.setdefault(impl.trait_full, {}).setdefault(
                impl.record, {one: works(two) for one, two in written.items() if one in info.required})
            if any(two for two in self.written[impl.trait_full][impl.record].values()):
                continue  # this type works: it is not the empty one
            if not all(one in written for one in info.required):
                continue  # it leaves a demanded method to someone else
            if marked_out(impl.node) or not empty_of(struct):
                continue  # a stub the compiler builds only for a test, or a type with data of its own
            if not any(returns_neutral(two) for one, two in written.items() if one in info.required):
                continue  # every body is an empty hook of the parent: a stub, not an empty object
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
            queue += [signs.resolve(word, one.source, one.space) or word for word in one.parents]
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


SIGN = NullObjectSign
