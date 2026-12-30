"""C# builder: MemberwiseClone makes the changed copy, then a field of it is set and returned."""
from ...trees.class_signs import Call, bare, walk
from ...trees.nodes import text
from ._classes import BuilderSign as BuilderBase


class BuilderSign(BuilderBase):
    def copy_fluent_field(self, function, one, own, params, returns):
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


SIGN = BuilderSign
