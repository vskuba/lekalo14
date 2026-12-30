"""Builder: a type changes its own fields by value and then makes another type of the project.

Three or more methods take `self` by value, return `Self` and set a field of the type; a method named `build` or
similar makes the product by a construction or a `::new` call. Setters that borrow the object, or only two of
them, are no builder.
"""
from ...trees.rust_signs import add, base, is_self_field, text, walk


class BuilderSign:
    def __init__(self):
        self.rows = []  # (record, file, line, parts)

    def read(self, signs, source):
        for impl in signs.file_impls.get(source, ()):
            if impl.trait_word:
                continue
            struct = signs.structs.get(impl.record)
            if struct is None or impl.record not in signs.language.records:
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
                made = signs.resolve(base(return_type), impl.source, impl.space) if return_type is not None else None
                if not made or made == impl.record or made not in signs.language.kinds:
                    continue
                if any((one.type == 'struct_expression' and signs.resolve(base(one.child_by_field_name('name')),
                          impl.source, impl.space) == made)
                       or (one.type == 'call_expression' and one.child_by_field_name('function') is not None
                           and one.child_by_field_name('function').type == 'scoped_identifier'
                           and text(one.child_by_field_name('function')).endswith('::new')
                           and signs.resolve(base(one.child_by_field_name('function')).split('.')[0],
                                                  impl.source, impl.space) == made)
                       for one in walk(function)):
                    self.rows.append((impl.record, impl.source.rel, function.start_point.row + 1,
                                      {impl.record, made}))
                    break

    def join(self, signs, records):
        for record, rel, line, parts in self.rows:
            if record in records:
                add(records[record], 'builder', record, rel, line, parts)


SIGN = BuilderSign
