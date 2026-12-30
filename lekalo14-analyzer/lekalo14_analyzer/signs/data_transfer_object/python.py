"""Data Transfer Object: three or more classes only carry data, their fields are checked by pydantic."""
import ast

from ...sign_groups import add
from ...signs_py import FUNCTIONS

BASES = ('pydantic.BaseModel', 'pydantic.main.BaseModel')
CHECKS = ('validator', 'field_validator', 'model_validator', 'root_validator', 'field_serializer', 'model_serializer',
          'computed_field')


def only_checks(node):
    """Whether every method of the class is a check of its fields: a class with work of its own is no carrier."""
    return all(any(ast.unparse(one.func if isinstance(one, ast.Call) else one).rpartition('.')[2] in CHECKS
                   for one in method.decorator_list)
               for method in node.body if isinstance(method, FUNCTIONS))


class Sign:
    """The Data Transfer Object sign of Python."""

    def __init__(self):
        self.carriers = {}  # class without work of its own -> its line

    def read(self, reader, tree, module, rel, resolver):
        self.carriers.update((full, node.lineno) for node, full in reader.classes if only_checks(node))

    def join(self, records, types):
        parts = {one for base in BASES for one in types.below(base) if one in self.carriers}
        if len(parts) >= 3:
            first = min(parts, key=lambda one: (types.all[one]['file'], self.carriers[one]))
            add(types.all[first], 'data_transfer_object', 'pydantic.BaseModel', types.all[first]['file'], self.carriers[first], parts)


SIGN = Sign
