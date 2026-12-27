"""Lazy load: a method looks whether its own field is empty, makes the value, keeps it there and gives it back.

The field is a cell of the language (`OnceCell`, `OnceLock`, `LazyLock`, `Lazy`) or an `Option`, and it is filled
in place: `self.x.get_or_init(..)`, `self.x.get_or_insert_with(..)`, or `if self.x.is_none() { self.x = Some(..) }`.
With a full field the same method gives the same field back, so nothing is made a second time and no error is thrown.
None of these: a value asked for by a key the caller brings (that is a cache or an identity map), a field filled
without ever being looked at, a getter that only reads another object, a maker that throws when the field is empty.
"""
from ...trees.rust_signs import (PLAIN, add, call_on, field_root, given_back, head, is_self_field, made,
                                method_of, text, type_args, walk)

FILLS = {'get_or_init', 'get_or_insert_with', 'get_or_insert'}
EMPTY = {'is_none', 'is_empty'}
THROWS = {'panic', 'todo', 'unimplemented', 'assert', 'assert_eq'}
MAKERS = ('call_expression', 'struct_expression', 'macro_invocation')


SCALARS = PLAIN | {'bool', 'u8', 'u16', 'u32', 'u64', 'u128', 'usize', 'i8', 'i16', 'i32', 'i64', 'isize', 'f32', 'f64',
                   'char', 'str', 'SocketAddr', 'Result'}


def cell_of(node):
    """'cell' for OnceCell/OnceLock, 'lazy' for LazyLock/Lazy, 'option' for an Option of objects, else None."""
    if node is None:
        return None
    word = head(node)
    if word not in ('OnceCell', 'OnceLock', 'LazyLock', 'Lazy', 'Option'):
        return None
    args = type_args(node)
    while args and head(args[0]) == 'Option':
        args = type_args(args[0])
    if not args:
        return None
    if head(args[0]) in SCALARS:
        return None  # a lazily counted number is a memo, not a loaded value
    return {'OnceCell': 'cell', 'OnceLock': 'cell', 'LazyLock': 'lazy', 'Lazy': 'lazy'}.get(word, 'option')


class LazyLoadSign:
    def __init__(self):
        self.found = {}  # record -> [[field, file, line]]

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
            for function in impl.functions:
                body = signs.body(function)
                if body is None or self.throwing(body):
                    continue
                for field, kind in cells.items():
                    line = self.lazy(signs, body, field, kind)
                    if line is None:
                        continue
                    rows = self.found.setdefault(impl.record, [])
                    if not any(one[0] == field for one in rows):
                        rows.append([field, impl.source.rel, line])

    def throwing(self, body):
        """A method that gives up with an error when the field is empty loads nothing lazily."""
        for one in walk(body):
            if one.type == 'macro_invocation':
                word = text(one.child_by_field_name('macro'))
                if word.split('.')[-1] in THROWS:
                    return True
            if one.type == 'call_expression' and method_of(one)[0] in ('get_or_try_init', 'try_get'):
                return True
        return False

    def lazy(self, signs, body, field, kind):
        """The line where the method fills its own empty field and gives it back."""
        if kind == 'lazy':
            for value in given_back(body):
                if field_root(value) == field or any(is_self_field(two, field) for two in walk(value)):
                    node = signs.structs  # only to keep the reader honest: the maker stands in the field itself
                    return value.start_point.row + 1
            return None
        for one in walk(body):
            if one.type == 'call_expression':
                word, receiver, args = method_of(one)
                if word not in FILLS or field_root(receiver) != field or not args:
                    continue  # a chain through a key is a cache, not a field of its own
                if not self.makes(args[0]):
                    continue
                if self.gives_back(body, field, one):
                    return one.start_point.row + 1
            elif one.type == 'if_expression':
                line = self.fills(signs, one, field, body)
                if line is not None:
                    return line
        return None

    def fills(self, signs, node, field, body):
        """`if self.x.is_none() { self.x = Some(made) }` with the field given back after it."""
        condition = node.child_by_field_name('condition')
        if condition is None:
            return None
        checked = any(call_on(condition, word) and is_self_field(method_of(condition)[1], field)
                      for word in EMPTY) if condition.type == 'call_expression' else any(
            t.type == 'call_expression' and call_on(t, word) and is_self_field(method_of(t)[1], field)
            for t in walk(condition) for word in EMPTY)
        if not checked:
            return None
        made_here = None
        for one in walk(node):
            if one.type == 'assignment_expression' and is_self_field(one.child_by_field_name('left'), field):
                value = one.child_by_field_name('right')
                inner = value.child_by_field_name('arguments').named_children if value is not None \
                    and value.type == 'call_expression' and method_of(value)[0] == 'Some' else None
                given = (inner[0] if inner else value)
                if given is not None and self.makes(given):
                    made_here = one.start_point.row + 1
        if made_here is None:
            return None
        for value in given_back(body):
            if field_root(value) == field or any(is_self_field(two, field) for two in walk(value)):
                return made_here
        return None

    def gives_back(self, body, field, call):
        """The method answers with the field it just filled: the call itself, or a read of the field after it."""
        for value in given_back(body):
            if any(two is not None and self.same(two, call) for two in walk(value)):
                return True
            if field_root(value) == field or any(is_self_field(two, field) for two in walk(value)):
                if value.start_point.row >= call.start_point.row:
                    return True
        return False

    def same(self, one, other):
        return one.type == other.type and one.start_byte == other.start_byte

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
