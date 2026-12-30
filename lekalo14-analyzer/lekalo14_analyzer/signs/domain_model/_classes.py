"""Common part of Domain Model for Java and C#: classes a mapper keeps, marked by the mapper itself."""
from ...sign_groups import add


class DomainModelBase:
    def __init__(self):
        self.lines = {}  # class -> (file, line)

    def read(self, signs, one, source, space):
        self.lines[one.name] = (source.rel, one.node.start_point.row + 1)
        if signs.language.types_of.get(one.node.type) != 'class':
            return
        self.read_marks(signs, one, source, space)

    def read_marks(self, signs, one, source, space):
        """The mapper marks or base classes a language gives its domain model."""

    def emit(self, types, proof, parts):
        parts = {one for one in parts if one in types.all}
        if len(parts) < 3:
            return
        first = min(parts, key=lambda one: self.lines.get(one, ('', 1 << 30)))
        rel, line = self.lines.get(first, (types.all[first]['file'], 1))
        add(types.all[first], 'domain_model', proof, rel, line, parts)
