"""Joins the signs of design patterns into groups, the same for every language whose reader is written in Python.

A reader sees one class at a time; only here all classes are known, so a sign can be proved: the class is of the type it
wraps, the parent has the method. A record gets `groups`, each {kind, name, file, line, parts}.
"""
import re
from dataclasses import dataclass

WITH_HEIRS = ('decorator', 'chain_of_responsibility')
INSIDE = {'block', 'try_statement', 'try_with_resources_statement', 'using_statement', 'lock_statement', 'synchronized_statement', 'constructor_body'}
PLAIN = {'null_literal', 'true', 'false', 'boolean_literal', 'string_literal', 'decimal_integer_literal', 'integer_literal', 'field_access',
         'member_access_expression', 'default_expression'}
LOG = re.compile(r'(?i)(this\.)?_?log(ger)?\.')


@dataclass
class Way:
    """A call inside a method: its steps, the kept field, the hidden names and the optional way."""
    steps: list
    call: object
    held: object
    hidden: set
    optional: str


def last_of(step):
    """The last statement of a block, or the statement itself."""
    while step is not None and step.type in ('block', 'else_clause'):
        step = step.named_children[-1] if step.named_children else None
    return step


class Types:
    """All classes of the project with their parents and heirs."""

    def __init__(self, records):
        self.all = {one['name']: one for one in records if one['kind'] != 'module'}
        self.children = {}
        for one in self.all.values():
            for parent in one['ext'] + one['impl']:
                self.children.setdefault(parent, []).append(one['name'])

    def above(self, name):
        found, queue = [], [name]
        while queue:
            one = self.all.get(queue.pop(), {})
            for parent in one.get('ext', []) + one.get('impl', []):
                if parent not in found:
                    found.append(parent)
                    queue.append(parent)
        return found

    def below(self, name):
        """The heirs one can create."""
        found, seen, queue = [], {name}, [name]
        while queue:
            for child in self.children.get(queue.pop(), ()):
                if child not in seen:
                    seen.add(child)
                    queue.append(child)
                    if self.all[child]['kind'] == 'class':
                        found.append(child)
        return found

    def methods(self, name):
        return {one for one in self.all.get(name, {}).get('methods', ()) if not one.startswith('__')}


def add(record, kind, name, file, line, parts):
    record.setdefault('groups', []).append({'kind': kind, 'name': name, 'file': file, 'line': line, 'parts': sorted(set(parts))})


def join_one_class(found, types, only=None):
    """Rows (kind, class, type it must be or None, file, line, methods passed on): one group for all classes of a type.

    `only` keeps the groups of one kind: the proof may turn a row of a wrapper into a proxy, so a sign gives all rows
    and takes its own kind.
    """
    groups = {}
    for kind, name, of_type, rel, line, same in found:
        if name not in types.all:
            continue
        above = types.above(name)
        if of_type == name and kind == 'composite':
            if not types.below(name):
                continue
        elif of_type == name:  # links of one class: the heirs do the work, the parent passes it on
            if sum(1 for one in types.below(name) if same & types.methods(one)) < 2:
                continue
        elif of_type is not None and of_type not in above:
            # a proxy may hold the real class: both are of one type then
            both = [one for one in types.above(of_type) if one in above and same & types.methods(one)] if kind != 'decorator' else []
            if not both:
                continue
            kind, of_type = kind if kind == 'composite' else 'proxy', both[0]
        can = types.methods(of_type)
        if of_type not in (None, name) and same and 2 * len(same & can) < len(can):
            continue  # one shared name is a question to a parent in a tree
        if of_type is None and kind in ('visitor', 'chain_of_responsibility'):
            shared = [one for one in above if one not in types.all or same & types.methods(one)]
            if not shared and kind != 'visitor':
                continue
            of_type = shared[-1] if shared else name  # the farthest parent names them all
        groups.setdefault((kind, of_type or name), []).append((name, rel, line))
    for (kind, of_type), rows in groups.items():
        if only not in (None, kind):
            continue
        name, rel, line = rows[0]
        parts = {one[0] for one in rows}
        if kind in WITH_HEIRS:  # heirs of a wrapper wrap too
            parts |= {heir for one in rows for heir in types.below(one[0])}
        add(types.all[name], kind, of_type, rel, line, parts)


def join_loops(loops, types):
    """Rows (kind, type of the parts, file, line, class with the loop): the parts are all heirs of the type, at least three."""
    for kind, of_type, rel, line, owner in dict.fromkeys(loops):
        if types.all.get(of_type, {}).get('kind') in ('interface', 'abstract'):
            parts = [one for one in types.below(of_type) if one != owner]
            # an owner of the same type is a composite, it does not choose
            if len(parts) >= 3 and of_type not in types.above(owner):
                add(types.all[owner], kind, of_type, rel, line, parts)

def one_name_per_class(records):
    """An active record is no domain model and no repository: its parts leave those groups."""
    rows = {one for record in records for group in record.get('groups', ()) if group['kind'] == 'active_record'
            for one in group['parts']}
    if not rows:
        return
    for record in records:
        if not record.get('groups'):
            continue
        kept = []
        for group in record['groups']:
            if group['kind'] in ('domain_model', 'repository'):
                group['parts'] = sorted(set(group['parts']) - rows)
                if len(group['parts']) < 3:
                    continue
            kept.append(group)
        record['groups'] = kept


def lambdas(node):
    """Calls on the part itself inside the lambdas of a call: part -> part.fits(x)."""
    from .trees.class_signs import Call, Reference, calls, text, walk
    for one in walk(node):
        if one.type == 'lambda_expression':
            names = {text(c) for c in walk(one.child_by_field_name('parameters')) if c.type in ('identifier', 'implicit_parameter')}
            for call in calls(one.child_by_field_name('body')):
                if text(call.object) in names:
                    yield call
        elif one.type == 'method_reference':  # Part::print
            yield Reference(text(one.named_children[-1]))


def loop_kind(body, part):
    """What a loop over a kept list does with each part: a strategy choice or a pipe step, or None."""
    from .trees.class_signs import Call, bare, calls, text
    steps = body.named_children if body.type == 'block' else [body]

    def on_part(node):
        node = bare(node)
        return node is not None and node.type in {'method_invocation', 'invocation_expression'} and text(Call(node).object) == part

    for i, step in enumerate(steps):
        if step.type == 'if_statement':
            condition = bare(step.child_by_field_name('condition'))
            refused = condition.type in ('unary_expression', 'prefix_unary_expression') and text(condition).startswith('!')
            then = step.child_by_field_name('consequence')
            inside = then.named_children if then.type == 'block' else [then]
            chosen = (steps[i + 1:] if inside and inside[0].type == 'continue_statement' else []) if refused else inside
            works = any(text(c.object) == part for one in chosen for c in calls(one))
            ends = any(one.type in ('return_statement', 'break_statement') for one in chosen)
            if on_part(condition.named_children[-1] if refused else condition) and works and ends:
                return 'strategy'
        if step.type == 'expression_statement' and step.named_children[0].type == 'assignment_expression':
            left, right = (step.named_children[0].child_by_field_name(one) for one in ('left', 'right'))
            if left.type == 'identifier' and on_part(right) and any(text(one) == text(left) for one in Call(bare(right)).args):
                return 'pipes_and_filters'
    return None


class WrapperWays:
    """How a method treats the call to the object it holds: a decorator, a proxy or a chain link."""

    def __init__(self, one):
        from .trees import class_signs as cs
        self.one = one
        self.Call = cs.Call
        self.Way = Way
        self.bare = cs.bare
        self.calls = cs.calls
        self.text = cs.text
        self.walk = cs.walk
        self.INSIDE = INSIDE
        self.PLAIN = PLAIN
        self.LOG = LOG
        self.KEPT = cs.KEPT
        self.last_of = last_of

    def is_kept(self, node, hidden):
        """field, field[key], field.get(key)."""
        node = self.bare(node)
        while node is not None and node.type in ('array_access', 'element_access_expression'):
            node = self.bare(node.child_by_field_name('array') or node.child_by_field_name('expression'))
        if node is not None and node.type in ('method_invocation', 'invocation_expression'):
            call = self.Call(node)
            node = call.object if self.KEPT.fullmatch(call.name) else None
        return self.one.held(node, hidden) is not None

    def refuses(self, step, hidden):
        """throw; return null; return this.kept: nothing is done, only told."""
        if step is not None and all(self.LOG.match(self.text(one)) for one in (step.named_children if step.type == 'block' else [step])):
            return True  # it only writes to the log
        step = self.last_of(step)
        if step is None:
            return False
        if step.type == 'throw_statement':
            return True
        if step.type != 'return_statement':
            return False
        value = self.bare(step.named_children[0]) if step.named_children else None
        return value is None or value.type in self.PLAIN or self.is_kept(value, hidden)

    def optional_way(self, held):
        """The way a field that may be missing asks for: a chain link or a decorator."""
        return 'chain_of_responsibility' if self.one.how.get(held) == 'set' else 'decorator'

    @staticmethod
    def way_holds(node, call):
        """Whether a node encloses the call node of this method."""
        return node is not None and node.start_byte <= call.node.start_byte and call.node.end_byte <= node.end_byte

    def passes_call(self, nodes, call):
        """Whether any of the nodes makes a call of the same name on another object."""
        return any(one.name == call.name and not one.on_itself for node in nodes for one in self.calls(node))

    def about_held(self, condition, held, hidden):
        """A condition that tests the kept field against null."""
        return condition is not None and any(one.type == 'null_literal' or self.text(one) == 'null' for one in self.walk(condition)) and any(
            self.one.held(one, hidden) == held for one in self.walk(condition))

    def way_of(self, steps, call, held, hidden):
        """Always passes the call on: decorator. Refuses or gives what it has kept: proxy. Works itself or passes on: chain."""
        Way = self.Way
        way = Way(steps, call, held, hidden, self.optional_way(held))
        outer = self.outer_way(way)
        if outer is not None:
            return outer
        for i, step in enumerate(steps):
            result = self.step_way(way, i, step)
            if result is not None:
                return result
        return 'decorator'

    def outer_way(self, way):
        """A parent expression around the call: a null guard or a compute call around the kept field."""
        up = way.call.node.parent
        while up is not None and up not in way.steps:
            result = self.wrapped_way(up, way)
            if result is not None:
                return result
            up = up.parent
        return None

    def wrapped_way(self, up, way):
        """The way one enclosing expression around the call asks for: a proxy or the optional chain."""
        if up.type == 'assignment_expression' and self.text(up.children[1]) == '??=' or up.type == 'binary_expression' and self.text(up.children[1]) == '??':
            if self.is_kept(up.named_children[0], way.hidden):
                return 'proxy'
        if up.type in ('method_invocation', 'invocation_expression') and self.Call(up).name in ('computeIfAbsent', 'GetOrAdd', 'GetOrCreate') and self.one.held(self.Call(up).object, way.hidden):
            return 'proxy'
        if up.type == 'conditional_access_expression' and self.one.how.get(way.held) == 'set':
            return way.optional
        return None

    def step_way(self, way, i, step):
        """The way one top-level statement takes the call: nested block, if statement or direct."""
        if self.way_holds(step, way.call) and step.type in self.INSIDE:
            body = step if step.type in ('block', 'constructor_body') else step.child_by_field_name('body')
            return self.way_of(body.named_children, way.call, way.held, way.hidden) if self.way_holds(body, way.call) else 'decorator'
        if step.type == 'if_statement':
            return self.if_way(way, i, step)
        if self.way_holds(step, way.call):
            return 'decorator'
        return None

    def if_way(self, way, i, step):
        """The way a call inside an if statement takes: condition, then or other branch."""
        condition = step.child_by_field_name('condition')
        then, other = step.child_by_field_name('consequence'), step.child_by_field_name('alternative')
        if self.way_holds(condition, way.call):
            return 'decorator'
        if self.way_holds(then, way.call) or self.way_holds(other, way.call):
            return self.branch_way(way, i, condition, then, other)
        return self.condition_way(way, step)

    def branch_way(self, way, i, condition, then, other):
        """The branch that holds the call: kept object, assigned field or passing on."""
        here, rest = (then, [other] if other is not None else way.steps[i + 1:]) if self.way_holds(then, way.call) else (other, [then])
        if self.about_held(condition, way.held, way.hidden):
            return way.optional
        if self.keeps_asked(way, condition, here):
            return 'proxy'
        if self.passes_call(rest, way.call):
            return 'decorator'
        tried = self.tries_itself(condition)
        alone = len(way.steps) == 1 and not rest and not tried
        if alone or rest and self.refuses(rest[-1], way.hidden):
            return 'proxy'
        return 'chain_of_responsibility'

    def keeps_asked(self, way, condition, here):
        """A branch that keeps what was asked or stored a value in the empty name."""
        asked = {self.text(one) for one in self.walk(condition) if one.type == 'identifier'}
        return any(one.type == 'assignment_expression' and self.way_holds(one, way.call)
                   and (self.is_kept(one.child_by_field_name('left'), way.hidden)
                        or self.text(one.child_by_field_name('left')) in asked) for one in self.walk(here))

    def tries_itself(self, condition):
        """A lone condition that asks its own object before passing the call on."""
        asked = self.bare(condition)
        return asked.type in ('unary_expression', 'prefix_unary_expression') and any(
            one.on_itself and one.name not in self.one.fields for one in self.calls(asked))

    def condition_way(self, way, step):
        """An if statement that does not hold the call itself, and what it says about the kept field."""
        condition = step.child_by_field_name('condition')
        then = step.child_by_field_name('consequence')
        if self.about_held(condition, way.held, way.hidden):
            if not any(one.type == 'assignment_expression' for one in self.walk(then)):
                return way.optional
            return None
        if not self.passes_call([step], way.call) and self.last_of(then) is not None and self.last_of(then).type in ('return_statement', 'throw_statement'):
            return 'proxy' if self.refuses(then, way.hidden) else 'chain_of_responsibility'
        return None


def wrapper_rows(signs, one, source, space):
    """All wrapper rows of one class, classified as decorator, proxy or chain of responsibility."""
    from .trees.class_signs import Call, calls, given, steps_of, text, walk
    if signs.language.types_of.get(one.node.type) == 'interface':
        return []

    def full(word):
        return signs.language.find(word, source, space) if word else None

    def asks_next(function, held, hidden):
        """if (next == null) return ...; return next.check(...)"""
        return any(c.type in ('binary_expression', 'is_pattern_expression') and 'null' in text(c) and any(one.held(x, hidden) == held for x in walk(c))
                   for c in walk(function)) or any(c.type == 'conditional_access_expression' for c in walk(function))

    def chain_calls_forward(function, call, held, how, hidden, steps):
        return how in ('given', 'set') and ways.way_of(steps, call, held, hidden) != 'decorator' or how == 'set' and asks_next(function, held, hidden)

    ways = WrapperWays(one)
    rows, seen = [], set()

    def add_row(kind, place, of_type=None, same=()):
        if kind in seen:
            return
        seen.add(kind)
        rows.append((kind, one.name, of_type, source.rel, place.start_point.row + 1, set(same)))

    forwards = {}
    for function in one.functions:
        if function in one.creates:
            continue
        own = text(function.child_by_field_name('name'))
        params = given(function.child_by_field_name('parameters'))
        hidden = {name for name, _ in params} | {text(c.child_by_field_name('name')) for c in walk(function) if c.type == 'variable_declarator'}
        kinds = dict(params)
        steps = steps_of(function)
        for call in [found for step in steps for found in calls(step)]:
            held = one.held(call.object, hidden)
            of_type = full(one.fields.get(held))
            if held and of_type and held not in one.static:
                how = one.how.get(held)
                if of_type == one.name:
                    if chain_calls_forward(function, call, held, how, hidden, steps):
                        add_row('chain_of_responsibility', call.node, one.name, [call.name])
                elif call.name == own and how:
                    forwards.setdefault(of_type, []).append(('proxy' if how == 'late' else ways.way_of(steps, call, held, hidden), call, own, held))
            called = text(call.object) if call.object is not None and call.object.type == 'identifier' else None
            if called in kinds:
                to_next = called.lower().startswith('next') and call.name == own and len(params) > 1
                if to_next or re.search(r'Chain$', kinds[called]) and call.args:
                    add_row('chain_of_responsibility', call.node, None, [own])
            if call.object is None and not call.by and call.name in kinds and call.name.lower().startswith('next') and len(params) > 1:
                add_row('chain_of_responsibility', call.node, None, [own])
    for of_type, rows_for in forwards.items():
        if len({held for _, _, _, held in rows_for}) > 1:
            continue  # a node with two sides, not a wrapper
        kinds = {way for way, _, _, _ in rows_for}
        kind = next(one_kind for one_kind in ('decorator', 'proxy', 'chain_of_responsibility') if one_kind in kinds)
        add_row(kind, rows_for[0][1].node, of_type, [own for _, _, own, _ in rows_for])
    return rows
