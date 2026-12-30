"""Strategy for Java and C#: a table of three or more parts chosen by a key, or picked by findFirst and a lambda."""
import re

from ...sign_groups import join_loops
from ...trees.class_wrappers import lambdas, loop_kind
from ...trees.class_signs import CALLS, LOOPS, Call, bare, calls, given, resolve, steps_of, text, walk

FIRST = re.compile(r'findFirst|findAny|First(OrDefault)?|Single(OrDefault)?|Find')


class StrategySign:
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
            for call in [found for step in steps for found in calls(step)]:
                inner = bare(call.object)
                if inner is not None and inner.type in CALLS and Call(inner).name in ('get', 'getOrDefault') and Call(inner).args:
                    table, key = one.held(Call(inner).object, hidden), Call(inner).args[0]
                elif inner is not None and inner.type == 'element_access_expression':
                    table, key = one.held(inner.child_by_field_name('expression'), hidden), inner
                else:
                    table = key = None
                if table in one.maps and 'literal' not in key.type:
                    self.loop(signs, source, space, one, one.maps[table], call.node)
                picked = one.root(call.object, hidden) if FIRST.fullmatch(call.name) else None
                if picked in one.lists and any(asked for asked in lambdas(call.node)):
                    self.loop(signs, source, space, one, one.lists[picked], call.node)
            for place in [found for step in steps for found in walk(step) if found.type in LOOPS]:
                at = place.child_by_field_name
                java = place.type == 'enhanced_for_statement'
                source_name = one.held(at('value') if java else at('right'), hidden)
                part = text(at('name') if java else at('left'))
                if source_name not in one.lists:
                    continue
                if loop_kind(at('body'), part) == 'strategy':
                    self.loop(signs, source, space, one, one.lists[source_name], place)

    def loop(self, signs, source, space, one, raw, place):
        resolved = resolve(signs, raw, source, space)
        if resolved:
            self.loops.append(('strategy', resolved, source.rel, place.start_point.row + 1, one.name))

    def join(self, signs, types, records):
        join_loops(self.loops, types)


SIGN = StrategySign
