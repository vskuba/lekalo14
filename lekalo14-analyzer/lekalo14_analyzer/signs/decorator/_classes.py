"""Decorator for Java and C#: a wrapper that always passes the call to a held object on, unchanged."""
from ...sign_groups import join_one_class
from ...trees.class_wrappers import wrapper_rows


class DecoratorSign:
    def __init__(self):
        self.rows = []

    def read(self, signs, one, source, space):
        self.rows.extend(wrapper_rows(signs, one, source, space))

    def join(self, signs, types, records):
        join_one_class(self.rows, types, only='decorator')


SIGN = DecoratorSign
