"""Composite: a type of the trait holds a list of other ones and calls its own method on each of them.

The list holds the same trait and some other type of the project answers for it too; a holder beside no other type
is just a list. The loop through the field calls the method on every part, by `for` or by `iter().for_each`.
"""
from ...trees.rust_signs import (EVERYDAY, add, base, call_on, closure_params, field_root, head, held, text, type_args,
                                walk)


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


class CompositeSign:
    def __init__(self):
        self.rows = []  # (record, trait, file, line)

    def read(self, signs, source):
        for impl in signs.file_impls.get(source, ()):
            if not impl.trait_word or impl.trait_key in EVERYDAY:
                continue
            struct = signs.structs.get(impl.record)
            if struct is None or impl.record not in signs.language.records:
                continue
            line = self.composite(signs, impl, struct)
            if line is not None:
                self.rows.append((impl.record, impl.trait_full, impl.source.rel, line))

    def composite(self, signs, impl, struct):
        for field, (node, _) in struct.fields.items():
            held_one = list_held(node)
            if not held_one or not signs.matches_trait(held_one, impl, struct, impl.source, impl.space):
                continue
            if len(signs.trait_impls.get(impl.trait_key, ())) < 2:
                continue  # one holder of a list is a list, not a group: another type must act through the trait
            for function in impl.functions:
                own = text(function.child_by_field_name('name'))
                for one in walk(function):
                    if one.type == 'for_expression' and field_root(one.child_by_field_name('value')) == field:
                        part = text(one.child_by_field_name('pattern'))
                        if any(call_on(x, own) and x.child_by_field_name('function').child_by_field_name('value').type == 'identifier'
                               and text(x.child_by_field_name('function').child_by_field_name('value')) == part
                               for x in walk(one.child_by_field_name('body'))):
                            return one.start_point.row + 1
                    if one.type == 'call_expression' and call_on(one, 'for_each') \
                            and field_root(one.child_by_field_name('function').child_by_field_name('value')) == field:
                        args = one.child_by_field_name('arguments').named_children
                        if args and args[0].type == 'closure_expression' and any(
                                call_on(x, own) and x.child_by_field_name('function').child_by_field_name('value').type == 'identifier'
                                and text(x.child_by_field_name('function').child_by_field_name('value')) in closure_params(args[0])
                                for x in walk(args[0].child_by_field_name('body'))):
                            return one.start_point.row + 1
        return None

    def join(self, signs, records):
        for record, trait, rel, line in self.rows:
            if record in records:
                add(records[record], 'composite', trait, rel, line, [record])


SIGN = CompositeSign
