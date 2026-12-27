"""Lazy load for Java and C#: a method looks whether its own field is empty, makes the value,
keeps it and gives it back; with a full field it gives the same field, with no error thrown."""
from ...sign_groups import add
from ...trees.class_signs import (COLLECTIONS, CREATES, Call, bare, field_type_node, function_name,
                                  is_plain_type, return_type, return_values, short_of, walk)
from ...trees.nodes import base, given, text

class LazyLoadSign:
    def __init__(self):
        self.found = []  # (owner, file, line)

    def read(self, signs, one, source, space):
        if signs.language.types_of.get(one.node.type) != 'class' or not one.fields:
            return
        lazy_fields = {f for f in one.fields
                       if (n := field_type_node(one, f)) is not None and short_of(base(n)) == 'Lazy'}
        for function in one.functions:
            if function in one.creates or function.type == 'property_declaration':
                continue
            if given(function.child_by_field_name('parameters')):
                continue
            if 'static' in self.marks(function):
                continue
            if is_plain_type(return_type(function)) or return_type(function) in ('void', ''):
                continue
            if any(node.type == 'throw_statement' for node in walk(function)):
                continue
            if self.lazy_shape(function, one, lazy_fields):
                self.found.append((one.name, source.rel, function.start_point.row + 1))
                return

    @staticmethod
    def marks(function):
        words = set()
        for one in function.named_children:
            if one.type in ('modifiers', 'modifier'):
                words.update(text(c) for c in one.children)
        return words

    def lazy_shape(self, function, one, lazy_fields=()):
        returns = return_values(function)
        if not returns:
            return False
        nodes = list(walk(function))
        # C# `field ??= maker; return field;`
        for node in nodes:
            if node.type == 'assignment_expression' and len(node.children) > 1 and text(node.children[1]) == '??=':
                field = self.field_of(node.child_by_field_name('left'), one)
                if field and self.is_maker(node.child_by_field_name('right')) \
                        and all(self.field_of(r, one) == field for r in returns):
                    return True
        # `if (field == null) { field = maker; } return field;` (and the != form)
        for node in nodes:
            if node.type != 'if_statement':
                continue
            guard = self.guard_field(node.child_by_field_name('condition'), one)
            if not guard:
                continue
            branch = node.child_by_field_name('consequence')
            if self.is_not_null(node.child_by_field_name('condition')):
                branch = node.child_by_field_name('alternative')
            if branch is None:
                continue
            made = any(n.type == 'assignment_expression' and self.field_of(n.child_by_field_name('left'), one) == guard
                       and self.is_maker(n.child_by_field_name('right'))
                       and not self.is_copy(n.child_by_field_name('right'), one)
                       for n in walk(branch))
            if not made:
                # AtomicReference: field.set(maker) inside the guard
                made = any(n.type in ('method_invocation', 'invocation_expression')
                           and Call(n).name in ('set', 'Set') and self.field_of(Call(n).object, one) == guard
                           and Call(n).args and self.is_maker(Call(n).args[0]) for n in walk(branch))
            if made and all(self.field_of(r, one) == guard for r in returns):
                return True
        # C# Lazy<T> field made on first use, returned through .Value
        for field in lazy_fields:
            if self.lazy_field_made(one, field) and all(
                    self.field_of(r, one) == field and self.is_value_access(r) for r in returns):
                return True
        return False

    def lazy_field_made(self, one, field):
        """The Lazy<T> field is created with a factory: a lambda in its initializer or constructor."""
        for member in one.members:
            if member.type == 'field_declaration':
                for node in walk(member):
                    if node.type == 'variable_declarator' and text(node.child_by_field_name('name')) == field \
                            and any(c.type == 'lambda_expression' for c in walk(node)):
                        return True
        for function in one.creates:
            for node in walk(function):
                if node.type == 'assignment_expression':
                    left = node.child_by_field_name('left')
                    if self.field_of(left, one) == field and node.child_by_field_name('right') is not None \
                            and any(c.type == 'lambda_expression' for c in walk(node.child_by_field_name('right'))):
                        return True
        return False

    def is_value_access(self, node):
        node = bare(node)
        return node is not None and node.type in ('member_access_expression', 'field_access') \
            and text(node.child_by_field_name('name') or node.child_by_field_name('field')) == 'Value'

    def field_of(self, node, one):
        """The own field a node stands for: the field itself, or a get() on an AtomicReference field."""
        node = bare(node)
        if node is None:
            return None
        if node.type == 'identifier' and text(node) in one.fields:
            return text(node)
        if node.type in ('field_access', 'member_access_expression'):
            obj = node.child_by_field_name('object') or node.child_by_field_name('expression')
            if obj is not None and obj.type == 'this':
                name = text(node.child_by_field_name('field') or node.child_by_field_name('name'))
                return name if name in one.fields else None
            if obj is not None and obj.type == 'identifier' and text(obj) in one.fields:
                return text(obj)
        if node.type in ('method_invocation', 'invocation_expression'):
            call = Call(node)
            if call.name in ('get', 'Get'):
                obj = call.object
                if obj is not None and obj.type == 'identifier' and text(obj) in one.fields:
                    return text(obj)
        return None

    def guard_field(self, condition, one):
        """The field compared with null in a guard condition, or None."""
        condition = bare(condition)
        if condition is None:
            return None
        if condition.type == 'binary_expression':
            for left, right in ((condition.named_children[0], condition.named_children[1]),
                                (condition.named_children[1], condition.named_children[0])):
                if len(condition.named_children) >= 2 and right.type == 'null_literal':
                    return self.field_of(left, one)
        if condition.type == 'is_pattern_expression' and condition.named_children:
            if any(c.type == 'null_literal' for c in condition.named_children):
                return self.field_of(condition.named_children[0], one)
        if condition.type == 'prefix_unary_expression' and condition.named_children:
            inner = bare(condition.named_children[-1])
            if inner is not None and inner.type == 'identifier' and text(inner) in one.fields:
                return text(inner)
        return None

    @staticmethod
    def is_not_null(condition):
        condition = bare(condition)
        return condition is not None and condition.type == 'binary_expression' \
            and len(condition.children) > 1 and text(condition.children[1]) in ('!=', '<>')

    @staticmethod
    def is_maker(node):
        node = bare(node)
        return node is not None and (node.type in CREATES or node.type in ('method_invocation', 'invocation_expression'))

    @staticmethod
    def is_copy(node, one):
        """A collection made by copying another collection: `new ArrayList<>(getChildren())`."""
        for created in walk(node):
            if created.type in CREATES:
                holder = next((c for c in created.named_children if c.type == 'argument_list'), None)
                if holder is not None and any(c.type in ('method_invocation', 'invocation_expression')
                                              for c in holder.named_children):
                    return True
        return False

    def join(self, signs, types, records):
        for owner, rel, line in self.found:
            if owner in types.all:
                add(types.all[owner], 'lazy_load', owner, rel, line, [owner])


SIGN = LazyLoadSign
