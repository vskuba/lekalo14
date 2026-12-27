"""Template method: a ready method of a trait walks the steps that every type writes for itself.

The trait is the parent: its ready method calls `self.<step>(...)`, where `<step>` is a method the trait only demands.
Two or more types of this project write that step. The ready method is a skeleton, not a short form: it holds more
than one line, or calls more than one step. None of these: a step whose bodies all give back a new object (that is a
factory method), a step whose bodies all give back a constant, a step nobody writes, a trait of the language itself.
"""
from ...trees.rust_signs import (CONTAINERS, EVERYDAY, PLAIN, add, given_back, made, method_of, text, walk)

LITERALS = {'string_literal', 'integer_literal', 'float_literal', 'boolean_literal', 'unit_expression'}
NEUTRAL = {'None', 'default', 'new', 'Vec', 'String'}  # `None`, `Default::default()`: the neutral answer of a step


class TemplateMethodSign:
    def __init__(self):
        self.templates = {}  # trait record -> [method, [steps], file, line]

    # ---- read: one file at a time ----

    def read(self, signs, source):
        for name, info in signs.traits.items():
            if info.source is not source or info.word in EVERYDAY or not info.required:
                continue
            best = None
            for method, node in info.provided.items():
                body = node.child_by_field_name('body')
                if body is None:
                    continue
                steps = []
                for one in walk(body):
                    if one.type != 'call_expression':
                        continue
                    receiver = method_of(one)[1]
                    step = method_of(one)[0]
                    if receiver is not None and receiver.type == 'self' and step in info.required:
                        steps.append((step, one.start_point.row + 1))
                if len({one for one, _ in steps}) < 2:
                    continue  # one step, however often it is called: a short form, not a skeleton
                if best is None or len(steps) > len(best[1]) or (
                        len(steps) == len(best[1]) and steps[0][1] < best[3]):
                    best = [method, [one for one, _ in steps], source.rel, steps[0][1]]
            if best is not None:
                self.templates[name] = best

    # ---- join: all files are known ----

    def join(self, signs, records):
        for trait_full, (method, steps, rel, line) in self.templates.items():
            if trait_full not in records:
                continue
            parts, bodies = [], []
            for record in sorted(signs.below(trait_full)):
                if record == trait_full or records[record]['kind'] != 'class':
                    continue  # a module, or the trait itself, writes no step
                written = [self.step_body(signs, record, step, trait_full) for step in steps]
                if any(one is not None for one in written):
                    parts.append(record)
                    bodies += [one for one in written if one is not None]
            parts = sorted(set(parts))
            if len(parts) < 2 or not bodies:
                continue  # nobody writes the step, or only one type does
            working = [one for one in bodies if one != 'empty']
            if not working:
                continue  # every body is an empty hook: no step of an algorithm is written
            if all(two == 'new' for two in working):
                continue  # every body gives back a new object: a factory method
            if all(two == 'literal' for two in working):
                continue  # every body only names a constant
            add(records[trait_full], 'template_method', trait_full + '::' + method, rel, line, [trait_full] + parts)

    def step_body(self, signs, record, step, trait_full):
        """How one type writes the step: empty, a constant, a new object, or work."""
        for impl in signs.record_impls.get(record, ()):
            if impl.trait_full != trait_full and impl.trait_word != trait_full.split('.')[-1]:
                continue
            for function in impl.functions:
                if signs.own(function) != step:
                    continue
                return self.kind(signs, function)
        return None

    def kind(self, signs, function):
        """How the body of a step reads: nothing, a constant, a made object, or work."""
        body = signs.body(function)
        if body is None:
            return None
        lines = [one for one in body.named_children if one.type not in ('use_declaration', 'attribute_item')]
        if not lines:
            return 'empty'
        if len(lines) > 1 or lines[0].type == 'let_declaration':
            return 'work'
        one = lines[0]
        value = one.child_by_field_name('value')
        if value is None:
            value = one if one.type != 'expression_statement' else (one.named_children[0] if one.named_children else None)
        if value is None:
            return 'empty'
        if value.type in LITERALS or (value.type == 'call_expression' and method_of(value)[0] in NEUTRAL):
            return 'literal'
        if made(value) and not plain_answer(value):
            return 'new'
        return 'work'


def plain_answer(value):
    """A step that only gives back text or a number is a constant, not a made object."""
    inner = value.child_by_field_name('function') if value.type == 'call_expression' else value
    word = text(inner).split('::')[0] if inner is not None else ''
    return word in PLAIN or word in CONTAINERS
