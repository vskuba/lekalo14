"""Visitor for Java and C#: a method asks a parameter visitor for a visit method and gives itself to it."""
import re

from ...sign_groups import join_one_class
from ...trees.class_signs import calls, given, steps_of, text


class VisitorSign:
    def __init__(self):
        self.rows = []

    def read(self, signs, one, source, space):
        if signs.language.types_of.get(one.node.type) == 'interface':
            return
        for function in one.functions:
            if function in one.creates:
                continue
            own = text(function.child_by_field_name('name'))
            kinds = dict(given(function.child_by_field_name('parameters')))
            steps = steps_of(function)
            for call in [found for step in steps for found in calls(step)]:
                called = text(call.object) if call.object is not None and call.object.type == 'identifier' else None
                if called not in kinds:
                    continue
                by_type = re.fullmatch(r'(?i)visit', call.name) and 'Visitor' in kinds[called]
                if len(call.args) == 1 and text(call.args[0]) == 'this' and (by_type or re.match(r'[vV]isit[A-Z]', call.name)):
                    self.rows.append(('visitor', one.name, None, source.rel, call.node.start_point.row + 1, {own}))
                    return

    def join(self, signs, types, records):
        join_one_class(self.rows, types, only='visitor')


SIGN = VisitorSign
