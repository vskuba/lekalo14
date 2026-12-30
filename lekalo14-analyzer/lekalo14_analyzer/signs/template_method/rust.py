"""Template method: a ready method of a trait walks the steps that types of this project write for themselves.

The trait is the parent: its ready method calls `self.<step>(...)`, where `<step>` is a method the trait only demands.
A step is a method that DOES work: in two or more types its body is more than reading a field, naming a constant or one
call on a field — a getter of stored data is no step of an algorithm. The skeleton must order two or more such steps, or
one such step and a further statement of its own. None of these: a single call handed on (a short form of the step),
steps that only read data back (a computed property), a step every type makes a new object in (a factory method), one
type only, a trait of the language itself.
"""
from ...trees.rust_signs import (EVERYDAY, add, given_back, is_self_field, method_of, text, walk)

LITERALS = {'string_literal', 'integer_literal', 'float_literal', 'boolean_literal', 'unit_expression'}
READERS = {'as_ref', 'as_mut', 'deref', 'borrow', 'borrow_mut', 'clone'}   # the field, reached through the language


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
            info = signs.traits.get(trait_full)
            kinds, parts = {}, []
            for record in sorted(signs.below(trait_full)):
                if record == trait_full or records[record]['kind'] != 'class':
                    continue  # a module, or the trait itself, writes no step
                for step in set(steps):
                    here = self.step_fn(signs, record, step, trait_full)
                    if here is None:
                        continue
                    node, block = here
                    kinds.setdefault(step, []).append(self.kind(signs, node, block))
                    parts.append(record)
            parts = sorted(set(parts))
            real = [one for one, arr in kinds.items() if sum(1 for two in arr if two in ('new', 'work')) >= 2]
            if not real:
                continue  # every step only reads data back: a computed property, no skeleton
            if len(real) < 2 and not self.has_own(signs, info, method, steps):
                continue  # one step handed through an empty body: the parent orders nothing
            working = [one for arr in kinds.values() for one in arr if one != 'empty']
            if all(one == 'new' for one in working):
                continue  # every body gives back a new object: a factory method
            add(records[trait_full], 'template_method', trait_full + '::' + method, rel, line,
                [trait_full] + parts)

    def step_fn(self, signs, record, step, trait_full):
        """Where one type writes one step of the contract: the method and the block it stands in."""
        for impl in signs.record_impls.get(record, ()):
            if impl.trait_full != trait_full and impl.trait_word != trait_full.split('.')[-1]:
                continue
            for function in impl.functions:
                if signs.own(function) == step:
                    return function, impl
        return None

    def kind(self, signs, node, block):
        """How the body of a step reads: empty, a read of stored data, a made object, or work."""
        body = node.child_by_field_name('body')
        if body is None:
            return 'empty'
        lines = [one for one in body.named_children if one.type not in ('use_declaration', 'attribute_item')]
        if not lines:
            return 'empty'
        if len(lines) > 1 or lines[0].type == 'let_declaration':
            return self.heavy(lines)
        answer = given_back(body)
        value = answer[0] if answer else lines[0]
        if read_only(value):
            return 'read'
        if signs.maker(value, block.source, block.space):
            return 'new'
        return self.heavy(lines)

    def heavy(self, lines):
        """A body of several lines still reads nothing but data when every line is a read or a step call."""
        return 'work'

    def has_own(self, signs, info, method, steps):
        """Whether the skeleton holds a statement of its own besides calling the steps."""
        node = info.provided.get(method)
        body = node.child_by_field_name('body') if node is not None else None
        if body is None:
            return False
        for one in body.named_children:
            if one.type in ('use_declaration', 'attribute_item'):
                continue
            given = one.child_by_field_name('value') or one
            if given is one and one.type == 'expression_statement' and one.named_children:
                given = one.named_children[-1]  # the grammar hangs the expression under the statement
            if given is None or given.type != 'call_expression':
                return True  # a let, a test, a print, a loop: the parent has its own word to say
            receiver = method_of(given)[1]
            if receiver is None or receiver.type != 'self' or method_of(given)[0] not in steps:
                return True
        return False


def read_only(node):
    """A value taken out of the object: a constant, `self`, a field of it, or one call on such a field."""
    if node is None:
        return True
    if node.type in LITERALS:
        return True
    if node.type in ('identifier', 'scoped_identifier', 'type_identifier') and text(node) in ('None', 'true', 'false'):
        return True
    if node.type in ('self',) or text(node) == 'self':
        return True
    if node.type == 'field_expression':
        inner = node.child_by_field_name('value')
        return inner is not None and (is_self_field(inner) or read_only(inner))
    if node.type in ('reference_expression', 'parenthesized_expression'):
        return read_only(node.child_by_field_name('value') or (node.named_children[0] if node.named_children else None))
    if node.type == 'call_expression':
        receiver = method_of(node)[1]
        if receiver is None:
            return False  # `Some(..)`, `Vec::new()`: a value made here, not read out
        if not all(read_only(two) for two in method_of(node)[2]):
            return False  # a value made for the call is work of its own
        if is_self_field(receiver):
            return True   # one call on a field of the object: `self.raw.len()`
        if receiver.type == 'self':
            return True   # one call handed to the object itself: `self.screen_lines()` is a getter of it
        return read_only(receiver) and method_of(node)[0] in READERS
    return False


SIGN = TemplateMethodSign
