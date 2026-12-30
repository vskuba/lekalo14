"""Lazy load: a method looks whether its own field is empty, makes the value, keeps it there and gives it back.

The field is a cell of the language (`OnceCell`, `OnceLock`, `LazyLock`, `Lazy`) or an `Option`, and it is filled in
place: `self.x.get_or_init(..)`, `self.x.get_or_insert_with(..)`, or `if self.x.is_none() { self.x = Some(made) }`.
The method declares what it gives back, and EVERY way out gives the field itself, seen only through the wrappers of
the language (`as_ref`, `as_mut`, `unwrap`, `expect`, `deref`, `&`, `&mut`, `Ok(..)`, `Some(..)`); an error passed on
is allowed. None of these: a method that gives nothing back (it fills the field to work on it, not to hand it over),
a value that may not be made at all (`rx.try_recv().ok()`) in a field another method empties with `take()` — that is
a buffer, a value asked for by a key the caller brings, a field only mentioned inside the answer.
"""
from ...trees.rust_signs import (PLAIN, add, call_on, field_root, given_back, head, is_self_field, method_of, text,
                                type_args, walk)

FILLS = {'get_or_init', 'get_or_insert', 'get_or_insert_with'}
KEEPERS = {'OnceCell', 'OnceLock'}
LAZIES = {'LazyLock', 'Lazy'}
EMPTY = {'is_none'}
# the field itself, seen through these: none of them makes anything of the value, they only reach it
WRAPPERS = {'as_ref', 'as_mut', 'unwrap', 'expect', 'deref', 'deref_mut'}
GIVERS = {'Ok', 'Some'}
THROWS = {'panic', 'todo', 'unimplemented', 'bail', 'assert', 'assert_eq'}
MAKERS = ('call_expression', 'struct_expression', 'macro_invocation')

SCALARS = PLAIN | {'bool', 'u8', 'u16', 'u32', 'u64', 'u128', 'usize', 'i8', 'i16', 'i32', 'i64', 'isize', 'f32',
                   'f64', 'char', 'str', 'SocketAddr', 'Result'}


def cell_of(node):
    """'cell' for OnceCell/OnceLock, 'lazy' for LazyLock/Lazy, 'option' for an Option of objects, else None."""
    if node is None:
        return None
    word = head(node)
    if word not in KEEPERS | LAZIES | {'Option'}:
        return None
    args = type_args(node)
    while args and head(args[0]) == 'Option':
        args = type_args(args[0])
    if not args:
        return None
    if head(args[0]) in SCALARS:
        return None  # a lazily counted number is a memo, not a loaded value
    if word in KEEPERS:
        return 'cell'
    return 'lazy' if word in LAZIES else 'option'


def error_answer(node):
    """A way out that passes an error on: `return Err(e)`, `ask()?`, `bail!(..)`, `panic!(..)`."""
    while node is not None:
        if node.type in ('reference_expression', 'parenthesized_expression'):
            node = node.child_by_field_name('value')
            continue
        if node.type == 'try_expression':
            return True
        if node.type == 'macro_invocation':
            return text(node.child_by_field_name('macro')).split('.')[-1] in THROWS
        if node.type == 'call_expression':
            return method_of(node)[0] == 'Err'
        return False
    return False


def field_of(node):
    """The name behind `self.<name>`."""
    return text(node.child_by_field_name('field')) if node is not None and node.type == 'field_expression' else ''


class LazyLoadSign:
    def __init__(self):
        self.found = {}  # record -> [[field, file, line]]
        self.emptied_by = {}  # record -> the set of fields some method takes back out
        self.lazy_by = {}  # record -> the line where a `LazyLock::new(..)` makes a value

    # ---- read: one file at a time ----

    def read(self, signs, source):
        for impl in signs.file_impls.get(source, []):
            if impl.record not in signs.language.records:
                continue
            struct = signs.structs.get(impl.record)
            if struct is None:
                continue
            cells = {}
            for field, (node, _) in list(struct.fields.items()) + list(struct.placed.items()):
                kind = cell_of(node)
                if kind is not None:
                    cells[field] = kind
            if not cells:
                continue
            taken = self.taken(signs, impl)
            methods = [one for block in signs.record_impls.get(impl.record, [impl]) for one in block.functions]
            for function in impl.functions:
                body = signs.body(function)
                if body is None:
                    continue
                for field, kind in cells.items():
                    if field in taken:
                        continue  # another method takes the value out again: a buffer, not a lazy field
                    line = self.lazy(signs, function, body, field, kind, impl, methods)
                    if line is None:
                        continue
                    rows = self.found.setdefault(impl.record, [])
                    if not any(one[0] == field for one in rows):
                        rows.append([field, impl.source.rel, line])

    def taken(self, signs, impl):
        """The fields some method of the type pulls back out with `take()` — buffers, not lazy fields."""
        if impl.record in self.emptied_by:
            return self.emptied_by[impl.record]
        out = set()
        for block in signs.record_impls.get(impl.record, [impl]):
            for function in block.functions:
                for one in walk(function):
                    if one.type == 'call_expression' and method_of(one)[0] == 'take':
                        receiver = method_of(one)[1]
                        if is_self_field(receiver):
                            out.add(field_of(receiver))
        self.emptied_by[impl.record] = out
        return out

    # ---- the one method that fills its field and gives it ----

    def lazy(self, signs, function, body, field, kind, impl, methods):
        """The line where the method fills its own empty field and every way out gives that field back."""
        declared = function.child_by_field_name('return_type')
        if declared is None or head(declared) in ('', '()', 'unit'):
            return None  # nothing is given back: the field is worked on, not loaded for the caller
        fill = self.fill_of(signs, body, field, kind, impl, methods)
        if fill is None:
            return None
        answers = given_back(body)
        if not answers:
            return None
        for value in answers:
            if error_answer(value):
                continue  # an error passed on says nothing about the field
            if not self.only_field(value, field):
                return None  # the answer is built of the field, not the field itself
        return fill

    def fill_of(self, signs, body, field, kind, impl, methods):
        """The line where the method makes the value and keeps it in its own field."""
        for one in walk(body):
            if one.type != 'call_expression':
                continue
            word, receiver, args = method_of(one)
            if word not in FILLS or not args:
                continue  # which field the answer gives back is settled below, where it matters
            if self.makes(args[0]):
                return one.start_point.row + 1
        for one in walk(body):
            if one.type != 'if_expression':
                continue
            line = self.fills(one, field, body)
            if line is not None:
                return line
        if kind == 'lazy':
            return self.made_later(signs, field, impl, methods)
        return None

    def fills(self, node, field, body):
        """`if self.x.is_none() { self.x = Some(made) }` with the field given back after it."""
        condition = node.child_by_field_name('condition')
        if condition is None:
            return None
        checked = any(call_on(two, word) and is_self_field(method_of(two)[1], field)
                      for two in ([condition] + list(walk(condition))) for word in EMPTY if two.type == 'call_expression')
        if not checked:
            return None
        for one in walk(node):
            if one.type != 'assignment_expression' or not is_self_field(one.child_by_field_name('left'), field):
                continue
            value = one.child_by_field_name('right')
            inner = value.child_by_field_name('arguments').named_children if value is not None \
                and value.type == 'call_expression' and method_of(value)[0] in GIVERS else None
            if not inner or not self.makes(inner[0]):
                continue  # `= rx.try_recv().ok()` may give nothing: the field is a buffer, not a loaded value
            return one.start_point.row + 1
        return None

    def made_later(self, signs, field, impl, methods):
        """A `LazyLock` field is filled by the language itself: the maker stands in `LazyLock::new(..)`."""
        if impl.record in self.lazy_by:
            return self.lazy_by[impl.record]
        for function in methods:
            for one in walk(function):
                if one.type != 'call_expression' or method_of(one)[0] != 'new':
                    continue
                inner = one.child_by_field_name('function')
                if inner is None:
                    continue
                root = text(inner).split('::')[0] if inner.type == 'scoped_identifier' else ''
                if inner.type == 'field_expression':
                    root = head(method_of(one)[1])
                if root not in LAZIES:
                    continue
                args = method_of(one)[2]
                if args and self.makes(args[0]):
                    self.lazy_by[impl.record] = one.start_point.row + 1
                    return one.start_point.row + 1
        self.lazy_by[impl.record] = None
        return None

    def only_field(self, node, field):
        """The field itself, seen only through the wrappers of the language, or the fill call on it."""
        while node is not None:
            if node.type in ('reference_expression', 'parenthesized_expression'):
                node = node.child_by_field_name('value')
                continue
            if node.type == 'call_expression':
                word, receiver, args = method_of(node)
                if word in WRAPPERS:
                    node = receiver
                    continue
                if word in GIVERS and len(args) == 1:
                    node = args[0]
                    continue
                return word in FILLS and field_root(receiver) == field
            if node.type == 'field_expression':
                return is_self_field(node, field)
            return False
        return False

    def makes(self, node):
        """A value made here: a call, a construction, a closure that makes one — not a literal, not plain data."""
        if node is None:
            return False
        if node.type == 'closure_expression':
            inner = node.child_by_field_name('body')
            if inner is None:
                return False
            last = inner.named_children[-1] if inner.type == 'block' and inner.named_children else inner
            return self.makes(last)
        if node.type in ('string_literal', 'integer_literal', 'float_literal', 'boolean_literal', 'array_expression'):
            return False
        if node.type == 'reference_expression':
            return self.makes(node.child_by_field_name('value'))
        if node.type in MAKERS:
            word = head(node.child_by_field_name('function')) if node.type == 'call_expression' else ''
            return word.split('.')[-1] not in PLAIN
        if node.type in ('scoped_identifier', 'scoped_type_identifier'):
            return text(node).split('::')[0][:1].isupper()  # `Conf::read` given as the maker itself
        return False

    # ---- join: all files are known ----

    def join(self, signs, records):
        for record, rows in self.found.items():
            if record not in records:
                continue
            for field, rel, line in rows:
                add(records[record], 'lazy_load', record, rel, line, [record])


SIGN = LazyLoadSign
