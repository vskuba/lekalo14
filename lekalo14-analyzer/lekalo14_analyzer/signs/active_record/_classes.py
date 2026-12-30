"""Common part of Active Record for Java and C#: a class is a row of a table and saves itself."""
import re

from ...sign_groups import add
from ...trees.marks import is_abstract
from ...trees.nodes import text

SELF_WRITE = re.compile(r'\bthis\.(?:persist|delete|save|insert|update)\b|'
                        r'\.(?:persist|merge|save|insert|update|delete|add|remove|attach)\s*\(\s*this\b',
                        re.IGNORECASE)


class ActiveRecordBase:
    def __init__(self):
        self.lines = {}  # class -> (file, line)
        self.self_write = set()  # classes whose methods write the class itself

    def read(self, signs, one, source, space):
        self.lines[one.name] = (source.rel, one.node.start_point.row + 1)
        if signs.language.types_of.get(one.node.type) != 'class' or is_abstract(one):
            return
        if any(SELF_WRITE.search(text(fn)) for fn in one.functions if fn.child_by_field_name('body') is not None):
            self.self_write.add(one.name)
        self.read_marks(signs, one, source, space)

    def read_marks(self, signs, one, source, space):
        """The marks or bases a language gives its own active records."""

    def emit(self, types, proof, parts):
        parts = {one for one in parts if one in types.all}
        if len(parts) < 3:
            return
        first = min(parts, key=lambda one: self.lines.get(one, ('', 1 << 30)))
        rel, line = self.lines.get(first, (types.all[first]['file'], 1))
        add(types.all[first], 'active_record', proof, rel, line, parts)
