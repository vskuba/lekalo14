"""Proxy: a wrapper of the trait it implements.
A type of the trait holds another one behind the trait and lets the call through only on a condition,
or makes the object when it is first needed.
"""
from ...trees.rust_signs import add
from ..decorator._rust_wrapper import wrapper_kind


class ProxySign:
    def __init__(self):
        self.rows = []  # (record, trait, file, line)

    def read(self, signs, source):
        for impl in signs.file_impls.get(source, ()):
            found = wrapper_kind(signs, impl)
            if found and found[0] == 'proxy':
                _kind, record, trait, rel, line = found
                self.rows.append((record, trait, rel, line))

    def join(self, signs, records):
        for record, trait, rel, line in self.rows:
            if record in records:
                add(records[record], 'proxy', trait, rel, line, [record])


SIGN = ProxySign
