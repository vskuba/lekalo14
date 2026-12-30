"""State: a context holds the trait of its state behind a box and the state types go on to the next one.

Three or more types of the project write the trait, and one of them returns or sets the next state: a function
declared to answer with Box<dyn State>, or a function that makes a state by Box::new and sets it on itself.
"""
from ...trees.rust_signs import add, base, held, is_self_field, text, walk


class StateSign:
    def __init__(self):
        self.candidates = []  # (record, struct, field, line, held kind, word)

    def read(self, signs, source):
        for record_name, struct in signs.structs.items():
            if struct.source is not source:
                continue
            if record_name not in signs.language.records:
                continue
            for field, (node, line) in struct.fields.items():
                h = held(node)
                if not h or h[0] != 'dyn':
                    continue
                self.candidates.append((record_name, struct, field, line, h))

    def join(self, signs, records):
        done = set()
        for record_name, struct, field, line, h in self.candidates:
            if record_name in done or record_name not in records:
                continue
            key = signs.trait_key(h[1], struct.source, struct.space)
            implementers = signs.trait_impls.get(key, set())
            if len(implementers) >= 3 and self.nexts_one_of(signs, key, h[1]):
                name = signs.resolve(h[1], struct.source, struct.space) or h[1]
                add(records[record_name], 'state', name, struct.source.rel, line, implementers)
                done.add(record_name)

    def nexts_one_of(self, signs, key, word):
        """One of the types of the trait returns or sets the next one: Box<dyn State> or Box::new(...)."""
        for impl in signs.impls:
            if impl.trait_key != key:
                continue
            for function in impl.functions:
                return_type = function.child_by_field_name('return_type')
                if return_type is not None:
                    h = held(return_type)
                    if h and h[0] == 'dyn' and h[1].split('.')[-1] == word.split('.')[-1]:
                        return True
                if any(one.type == 'call_expression' and one.child_by_field_name('function') is not None
                       and one.child_by_field_name('function').type == 'scoped_identifier'
                       and text(one.child_by_field_name('function')).endswith('::new')
                       and base(one.child_by_field_name('function')).split('.')[0] == 'Box'
                       for one in walk(function)) and any(
                        one.type == 'assignment_expression' and is_self_field(one.child_by_field_name('left'))
                        for one in walk(function)):
                    return True
        return False


SIGN = StateSign
