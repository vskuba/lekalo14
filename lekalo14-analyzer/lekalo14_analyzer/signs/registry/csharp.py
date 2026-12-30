"""C# registry: a Dictionary filled by a writer and read back by a getter, TryGetValue included."""
from ...trees.class_signs import Call, text, walk
from ._classes import RegistryBase


class RegistrySign(RegistryBase):
    def getter_key(self, value, one, field, params, function):
        if value is not None and value.type == 'identifier':
            # C# TryGetValue: the returned local was declared in the out argument of the call
            for node in walk(function):
                if node.type in ('method_invocation', 'invocation_expression'):
                    call = Call(node)
                    if call.name == 'TryGetValue' and one.held(call.object, set()) == field and len(call.args) >= 2 \
                            and call.args[0].type == 'identifier' and text(call.args[0]) in params:
                        for arg in call.args[1:]:
                            if text(arg) == text(value) or text(arg).endswith(' ' + text(value)):
                                return text(call.args[0])
        return super().getter_key(value, one, field, params, function)


SIGN = RegistrySign
