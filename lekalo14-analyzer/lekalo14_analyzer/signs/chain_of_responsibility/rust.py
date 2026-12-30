"""Chain of responsibility: a wrapper of the trait it implements.
A type of the trait holds the next one and either works itself or passes the call on.
"""
from ...trees.rust_signs import add
from ..decorator._rust_wrapper import wrapper_kind


class ChainOfResponsibilitySign:
    def __init__(self):
        self.rows = []  # (record, trait, file, line)

    def read(self, signs, source):
        for impl in signs.file_impls.get(source, ()):
            found = wrapper_kind(signs, impl)
            if found and found[0] == 'chain_of_responsibility':
                _kind, record, trait, rel, line = found
                self.rows.append((record, trait, rel, line))

    def join(self, signs, records):
        for record, trait, rel, line in self.rows:
            if record in records:
                add(records[record], 'chain_of_responsibility', trait, rel, line, [record])


SIGN = ChainOfResponsibilitySign
