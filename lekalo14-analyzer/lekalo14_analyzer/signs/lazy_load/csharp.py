"""C# lazy load: Lazy<T>.Value and the field made with ??= only when it is empty."""
from ...trees.class_signs import bare, field_type_node, short_of, text, walk
from ...trees.nodes import base
from ._classes import LazyLoadSign as LazyLoadBase


class LazyLoadSign(LazyLoadBase):
    def lazy_fields(self, one):
        return {f for f in one.fields
                if (n := field_type_node(one, f)) is not None and short_of(base(n)) == 'Lazy'}

    def nullish_shape(self, function, one, returns, nodes):
        # `field ??= maker; return field;`
        for node in nodes:
            if node.type == 'assignment_expression' and len(node.children) > 1 and text(node.children[1]) == '??=':
                field = self.field_of(node.child_by_field_name('left'), one)
                if field and self.is_maker(node.child_by_field_name('right')) \
                        and all(self.field_of(r, one) == field for r in returns) \
                        and self.only_returns_when_set(function, one, field, {node.id}):
                    return True
        return False

    def lazy_field_shape(self, function, one, lazy_fields, returns, nodes):
        # Lazy<T> field made on first use, returned through .Value
        for field in lazy_fields:
            if self.lazy_field_made(one, field) and all(
                    self.field_of(r, one) == field and self.is_value_access(r) for r in returns) \
                    and self.only_returns_when_set(function, one, field, set()):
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


SIGN = LazyLoadSign
