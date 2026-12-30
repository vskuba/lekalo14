"""Composite for Java and C#: a class walks a held list of parts and calls its own method on each part."""
from ...sign_groups import join_one_class
from ...trees.class_wrappers import lambdas
from ...trees.class_signs import LOOPS, calls, given, resolve, steps_of, text, walk


class CompositeSign:
    def __init__(self):
        self.rows = []

    def read(self, signs, one, source, space):
        if signs.language.types_of.get(one.node.type) == 'interface':
            return
        for function in one.functions:
            if function in one.creates:
                continue
            own = text(function.child_by_field_name('name'))
            params = given(function.child_by_field_name('parameters'))
            hidden = {name for name, _ in params} | {text(c.child_by_field_name('name')) for c in walk(function) if c.type == 'variable_declarator'}
            steps = steps_of(function)
            for call in [found for step in steps for found in calls(step)]:
                each = one.root(call.object, hidden)
                if each in one.lists and any(asked.name == own for asked in lambdas(call.node)):
                    self.rows.append(('composite', one.name, resolve(signs, one.lists[each], source, space),
                                      source.rel, call.node.start_point.row + 1, set()))
                    return
            for place in [found for step in steps for found in walk(step) if found.type in LOOPS]:
                at = place.child_by_field_name
                java = place.type == 'enhanced_for_statement'
                source_name = one.held(at('value') if java else at('right'), hidden)
                part = text(at('name') if java else at('left'))
                if source_name not in one.lists:
                    continue
                if any(c.name == own and text(c.object) == part for c in calls(at('body'))):
                    self.rows.append(('composite', one.name, resolve(signs, one.lists[source_name], source, space),
                                      source.rel, place.start_point.row + 1, set()))
                    return

    def join(self, signs, types, records):
        join_one_class(self.rows, types, only='composite')


SIGN = CompositeSign
