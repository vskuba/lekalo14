"""Builder for Java and C#: three or more methods set their own field and give back itself
(or a changed copy), and a method makes another object from two or more of those fields."""
from ...sign_groups import add
from ...trees.class_signs import (CREATES, Call, bare, function_name, return_type, return_values,
                                  short_of, walk)
from ...trees.nodes import base, given, text


class BuilderSign:
    def __init__(self):
        self.found = []  # (owner, file, line)

    def read(self, signs, one, source, space):
        if signs.language.types_of.get(one.node.type) != 'class' or not one.fields:
            return
        own = short_of(one.name)
        fluent_fields = set()
        fluent_count = 0
        for function in one.functions:
            if function in one.creates:
                continue
            field = self.fluent_field(function, one, own)
            if field:
                fluent_count += 1
                fluent_fields.add(field)
        if fluent_count < 3:
            return
        for function in one.functions:
            if function in one.creates:
                continue
            hit = self.making_line(function, one, own, fluent_fields)
            if hit:
                self.found.append((one.name, source.rel, hit))
                return

    def fluent_field(self, function, one, own):
        """The field a fluent method sets, or None."""
        if short_of(return_type(function)) != own:
            return None
        params = dict(given(function.child_by_field_name('parameters')))
        if not params:
            return None
        returns = return_values(function)
        if not returns:
            return None
        # shape 1: set own field from a parameter, return this
        if any(bare(r).type == 'this' for r in returns):
            for node in walk(function):
                if node.type == 'assignment_expression':
                    left, right = node.child_by_field_name('left'), node.child_by_field_name('right')
                    field = self.field_of(left, one)
                    if field and right is not None and right.type == 'identifier' and text(right) in params:
                        return field
            return None
        # shape 2: return a new copy of itself carrying every field, with the parameter in it
        for value in returns:
            value = bare(value)
            if value is not None and value.type in CREATES and short_of(base(value)) == own:
                args = []
                holder = next((c for c in value.named_children if c.type == 'argument_list'), None)
                args = list(holder.named_children) if holder is not None else []
                if any(a.type == 'argument' and a.named_children and a.named_children[-1].type == 'identifier'
                       and text(a.named_children[-1]) in params for a in args):
                    field = self.first_field_set(function, one, params)
                    if field:
                        return field
                return None
        # shape 3: C# MemberwiseClone, set a field on the copy, return the copy
        copies = {}
        for node in walk(function):
            if node.type == 'variable_declarator' and node.named_children:
                nm = text(node.child_by_field_name('name'))
                value = node.child_by_field_name('value') or (node.named_children[1] if len(node.named_children) > 1 else None)
                if nm and value is not None and value.type in ('method_invocation', 'invocation_expression') \
                        and Call(value).name == 'MemberwiseClone':
                    copies[nm] = value
        for copy_name in copies:
            for node in walk(function):
                if node.type == 'assignment_expression':
                    left, right = node.child_by_field_name('left'), node.child_by_field_name('right')
                    if left is not None and left.type in ('field_access', 'member_access_expression'):
                        obj = left.child_by_field_name('object') or left.child_by_field_name('expression')
                        if obj is not None and obj.type == 'identifier' and text(obj) == copy_name \
                                and right is not None and right.type == 'identifier' and text(right) in params:
                            return text(left.child_by_field_name('field') or left.child_by_field_name('name'))
            if any(bare(r).type == 'identifier' and text(bare(r)) == copy_name for r in returns):
                return None
        return None

    def first_field_set(self, function, one, params):
        """For an immutable fluent method, the field the parameter replaces: the one field
        whose own value is missing from the returned copy's arguments."""
        for value in return_values(function):
            value = bare(value)
            if value is not None and value.type in CREATES and short_of(base(value)) == short_of(one.name):
                used = set()
                for node in walk(value):
                    if node.type in ('field_access', 'member_access_expression'):
                        used.add(text(node.child_by_field_name('field') or node.child_by_field_name('name')))
                    elif node.type == 'identifier' and text(node) in one.fields:
                        used.add(text(node))
                missing = set(one.fields) - used
                if len(missing) == 1:
                    return next(iter(missing))
        return None

    @staticmethod
    def field_of(left, one):
        if left is None:
            return None
        if left.type in ('field_access', 'member_access_expression'):
            obj = left.child_by_field_name('object') or left.child_by_field_name('expression')
            name = text(left.child_by_field_name('field') or left.child_by_field_name('name'))
            if obj is not None and obj.type == 'this':
                return name if name in one.fields else None
            return None
        if left.type == 'identifier' and text(left) in one.fields:
            return text(left)
        return None

    def making_line(self, function, one, own, fluent_fields):
        """The line of a `new Other(...)` that uses two or more fluent fields, or None."""
        if short_of(return_type(function)) == own:
            return None
        for value in return_values(function):
            value = bare(value)
            if value is not None and value.type in CREATES and short_of(base(value)) != own:
                holder = next((c for c in value.named_children if c.type == 'argument_list'), None)
                if holder is not None and len(holder.named_children) == 1 and holder.named_children[0].type == 'this':
                    return value.start_point.row + 1  # `new Hero(this)`: the fields go through the builder
                used = set()
                for node in walk(function):
                    if node.type in ('field_access', 'member_access_expression'):
                        obj = node.child_by_field_name('object') or node.child_by_field_name('expression')
                        if obj is not None and obj.type == 'this':
                            used.add(text(node.child_by_field_name('field') or node.child_by_field_name('name')))
                    elif node.type == 'identifier' and text(node) in fluent_fields:
                        used.add(text(node))
                if len(used & fluent_fields) >= 2:
                    return value.start_point.row + 1
        return None

    def join(self, signs, types, records):
        for owner, rel, line in self.found:
            if owner in types.all:
                add(types.all[owner], 'builder', owner, rel, line, [owner])


SIGN = BuilderSign
