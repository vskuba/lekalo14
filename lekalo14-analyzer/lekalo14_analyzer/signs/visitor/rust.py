"""Visitor: an accept method hands the object itself to a visitor that comes from outside.

The visitor is a trait or a type named by the parameter, and the method calls visit... on it with `self` as the
first value. Only a bare method named accept counts; handing `&self` over or calling from another method does not.
"""
import re

from ...trees.rust_signs import add, base, text, walk


class VisitorSign:
    def __init__(self):
        self.rows = []  # (record, visitor name, file, line)

    def read(self, signs, source):
        for impl in signs.file_impls.get(source, ()):
            if impl.record not in signs.language.records:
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
                name = signs.resolve(word, impl.source, impl.space) if word else None
                for one in walk(function):
                    if one.type == 'call_expression' and one.child_by_field_name('function') is not None \
                            and one.child_by_field_name('function').type == 'field_expression' \
                            and one.child_by_field_name('function').child_by_field_name('value').type == 'identifier' \
                            and text(one.child_by_field_name('function').child_by_field_name('value')) == visitor \
                            and re.match(r'visit(_|[A-Z])', text(one.child_by_field_name('function').child_by_field_name('field'))) \
                            and one.child_by_field_name('arguments').named_children \
                            and one.child_by_field_name('arguments').named_children[0].type == 'self':
                        self.rows.append((impl.record, name or impl.record, impl.source.rel, one.start_point.row + 1))
                        break

    def join(self, signs, records):
        for record, name, rel, line in self.rows:
            if record in records:
                add(records[record], 'visitor', name, rel, line, [record])


SIGN = VisitorSign
