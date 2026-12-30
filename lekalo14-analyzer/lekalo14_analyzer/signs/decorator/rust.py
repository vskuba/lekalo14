"""Decorator: a wrapper of the trait it implements.
A type of the trait holds another one behind the trait and passes its own call on unconditionally.
"""
from ...trees.rust_signs import add
from ...trees.rust_wrappers import wrapper_kind


class DecoratorSign:
    def __init__(self):
        self.rows = []  # (record, trait, file, line)

    def read(self, signs, source):
        for impl in signs.file_impls.get(source, ()):
            found = wrapper_kind(signs, impl)
            if found and found[0] == 'decorator':
                _kind, record, trait, rel, line = found
                self.rows.append((record, trait, rel, line))

    def join(self, signs, records):
        for record, trait, rel, line in self.rows:
            if record in records:
                add(records[record], 'decorator', trait, rel, line, [record])


SIGN = DecoratorSign
