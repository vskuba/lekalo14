"""Chain of Responsibility for Java and C#: a handler does the work itself on some way and passes the rest on."""
from ...sign_groups import join_one_class
from ...trees.class_wrappers import wrapper_rows


class ChainOfResponsibilitySign:
    def __init__(self):
        self.rows = []

    def read(self, signs, one, source, space):
        self.rows.extend(wrapper_rows(signs, one, source, space))

    def join(self, signs, types, records):
        join_one_class(self.rows, types, only='chain_of_responsibility')


SIGN = ChainOfResponsibilitySign
