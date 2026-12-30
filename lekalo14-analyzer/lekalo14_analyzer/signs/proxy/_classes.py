"""Proxy for Java and C#: a wrapper that decides about access, or gives what it has kept, before calling a held object."""
from ...sign_groups import join_one_class
from ...trees.class_wrappers import wrapper_rows


class ProxySign:
    def __init__(self):
        self.rows = []

    def read(self, signs, one, source, space):
        self.rows.extend(wrapper_rows(signs, one, source, space))

    def join(self, signs, types, records):
        join_one_class(self.rows, types, only='proxy')


SIGN = ProxySign
