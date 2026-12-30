"""Pipes and Filters for Java and C#: a loop feeds each part the value the previous part gave back."""
from ...sign_groups import join_loops
from ...trees.class_wrappers import loop_kind
from ...trees.class_signs import LOOPS, given, resolve, steps_of, text, walk


class PipesAndFiltersSign:
    def __init__(self):
        self.loops = []  # (kind, resolved type of the parts, file, line, class with the loop)

    def read(self, signs, one, source, space):
        if signs.language.types_of.get(one.node.type) == 'interface':
            return
        for function in one.functions:
            if function in one.creates:
                continue
            params = given(function.child_by_field_name('parameters'))
            hidden = {name for name, _ in params} | {text(c.child_by_field_name('name')) for c in walk(function) if c.type == 'variable_declarator'}
            steps = steps_of(function)
            for place in [found for step in steps for found in walk(step) if found.type in LOOPS]:
                at = place.child_by_field_name
                java = place.type == 'enhanced_for_statement'
                source_name = one.held(at('value') if java else at('right'), hidden)
                part = text(at('name') if java else at('left'))
                if source_name not in one.lists:
                    continue
                if loop_kind(at('body'), part) != 'pipes_and_filters':
                    continue
                resolved = resolve(signs, one.lists[source_name], source, space)
                if resolved:
                    self.loops.append(('pipes_and_filters', resolved, source.rel, place.start_point.row + 1, one.name))

    def join(self, signs, types, records):
        join_loops(self.loops, types)


SIGN = PipesAndFiltersSign
