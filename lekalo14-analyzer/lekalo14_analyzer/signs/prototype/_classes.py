"""Prototype for Java and C#: a method hands out a copy of itself or of an object it has kept."""
import re

from ...trees.class_signs import CALLS, CREATES, KEPT, Call, bare, base, given, resolve, root_name, steps_of, text, value_of, walk
from ._join import join_prototypes


class PrototypeSign:
    def __init__(self):
        self.copies = []  # (class, method, file, line)
        self.kept_calls = []  # (method, receiver type, file, line)

    def read(self, signs, one, source, space):
        if signs.language.types_of.get(one.node.type) == 'interface':
            return
        for function in one.functions:
            if function in one.creates or any(part in source.rel for part in ('/jmh/', '/benchmark/', '/benchmarks/')):
                continue
            self.state_prototype(one, function, source, space, signs)

    def kept_receiver(self, node, one, hidden, full):
        node = bare(node)
        if node is None:
            return None
        if node.type in ('element_access_expression', 'array_access'):
            base_node = node.child_by_field_name('expression') or node.child_by_field_name('array')
            held = one.held(base_node, hidden)
            if held:
                if held in one.lists:
                    return full(one.lists[held])
                if held in one.maps:
                    return full(one.maps[held])
                if held in one.fields:
                    return full(one.fields[held])
            return None
        if node.type in CALLS:
            call = Call(node)
            if KEPT.fullmatch(call.name) or call.name in ('Get', 'GetValueOrDefault', 'TryGetValue', 'First', 'Single'):
                held = one.held(call.object, hidden)
                if held:
                    if held in one.lists:
                        return full(one.lists[held])
                    if held in one.maps:
                        return full(one.maps[held])
            return None
        held = one.held(node, hidden)
        if held and held not in one.lists and held not in one.maps and held in one.fields:
            return full(one.fields[held])
        return None

    @staticmethod
    def uncast(node):
        node = bare(node)
        while node is not None and node.type in ('cast_expression', 'parenthesized_expression'):
            inner = node.child_by_field_name('value') or node.child_by_field_name('expression')
            if inner is None and node.named_children:
                inner = node.named_children[-1]
            node = bare(inner)
        return node

    def state_prototype(self, one, function, source, space, signs):
        """Prototype copies: the rows join_prototypes() proves."""
        def full(word):
            return resolve(signs, word, source, space)

        rel = source.rel
        params = given(function.child_by_field_name('parameters'))
        hidden = {name for name, _ in params} | {text(c.child_by_field_name('name')) for c in walk(function) if c.type == 'variable_declarator'}
        for step in steps_of(function):
            for node in walk(step):
                if node.type not in CALLS:
                    continue
                call = Call(node)
                kept = self.kept_receiver(call.object, one, hidden, full)
                if kept:
                    self.kept_calls.append((call.name, kept, rel, call.node.start_point.row + 1))
        self.copy_method(one, function, full, rel)

    def copy_method(self, one, function, full, rel):
        """A method returning a copy of itself, unless it builds a new value by changing the copy."""
        own = text(function.child_by_field_name('name'))
        if own.lower() in ('snapshot', 'save', 'memento'):
            return  # a copy handed out for later restoring is a memento, not a prototype
        parameters = function.child_by_field_name('parameters')
        if parameters is not None and parameters.named_children:
            return

        def is_copy(node):
            node = bare(node)
            if node is None:
                return False
            for sub in walk(node):
                if sub.type in CREATES:
                    created = base(sub.child_by_field_name('type'))
                    if created and (created.split('.')[-1] == one.short or full(created) == one.name):
                        rows = sub.child_by_field_name('arguments')
                        if rows is None:
                            rows = next((c for c in sub.named_children if c.type in ('argument_list', 'arguments')), None)
                        if rows is not None and any(re.fullmatch(r'\s*this\s*', text(arg)) for arg in rows.named_children):
                            return True
                if sub.type in CALLS:
                    call = Call(sub)
                    if call.name == 'MemberwiseClone' or call.name == 'clone' and call.by == 'super':
                        return True
            return False

        copied, mutated = set(), set()
        for step in steps_of(function):
            for node in walk(step):
                if node.type == 'variable_declarator':
                    name = text(node.child_by_field_name('name'))
                    if name:
                        if is_copy(value_of(node)):
                            copied.add(name)
                        else:
                            copied.discard(name)
                elif node.type == 'assignment_expression':
                    left, right = node.child_by_field_name('left'), node.child_by_field_name('right')
                    if left is not None and left.type == 'identifier':
                        name = text(left)
                        if is_copy(right):
                            copied.add(name)
                        else:
                            copied.discard(name)
                    else:
                        root = root_name(left)
                        if root in copied:
                            mutated.add(root)
        for step in steps_of(function):
            for node in walk(step):
                if node.type != 'return_statement':
                    continue
                value = node.named_children[0] if node.named_children else None
                if is_copy(value):
                    self.copies.append((one.name, own, rel, function.start_point.row + 1))
                    return
                inner = self.uncast(value)
                if inner is not None and inner.type == 'identifier' and text(inner) in copied and text(inner) not in mutated:
                    self.copies.append((one.name, own, rel, function.start_point.row + 1))
                    return

    def join(self, signs, types, records):
        join_prototypes(self.copies, self.kept_calls, [], types)


SIGN = PrototypeSign
