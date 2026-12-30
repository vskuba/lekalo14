"""Iterator: a type of the project walks its own collection under Iterator or IntoIterator.

`next` pops, takes or drains a field of the type, a Vec or an iterator over a Vec; `into_iter` hands the Vec of the
type on. A type that walks nothing of its own, and a plain Vec field without the trait, are no iterator.
"""
from ...trees.rust_signs import add, call_on, head, is_self_field, text, walk


class IteratorSign:
    def __init__(self):
        self.rows = []  # (record, trait, file, line)

    def read(self, signs, source):
        for impl in signs.file_impls.get(source, ()):
            if impl.trait_word.split('.')[-1] not in ('Iterator', 'IntoIterator'):
                continue
            struct = signs.structs.get(impl.record)
            if struct is None or impl.record not in signs.language.records:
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
                                    self.rows.append((impl.record, impl.trait_full, impl.source.rel,
                                                      function.start_point.row + 1))
                                    break
                if name == 'into_iter' and impl.trait_word.split('.')[-1] == 'IntoIterator':
                    for one in walk(function):
                        if call_on(one, 'into_iter'):
                            inner = one.child_by_field_name('function').child_by_field_name('value')
                            if is_self_field(inner) and text(inner.child_by_field_name('field')) in struct.fields \
                                    and head(struct.fields[text(inner.child_by_field_name('field'))][0]) == 'Vec':
                                self.rows.append((impl.record, impl.trait_full, impl.source.rel,
                                                  function.start_point.row + 1))
                                break

    def join(self, signs, records):
        for record, trait, rel, line in self.rows:
            if record in records:
                add(records[record], 'iterator', trait, rel, line, [record])


SIGN = IteratorSign
