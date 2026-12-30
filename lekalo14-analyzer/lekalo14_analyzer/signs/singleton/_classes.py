"""Singleton for Java and C#: all constructors are private, one object of the class is made, a static field keeps it."""
from ...sign_groups import add
from ...trees.class_signs import base, marks, text, type_around, walk


class SingletonSign:
    def __init__(self):
        self.found = []  # (owner, file, line)

    def read(self, signs, one, source, space):
        if signs.language.types_of.get(one.node.type) == 'interface':
            return
        if not one.creates or not all('private' in marks(c) or signs.language.ending == '.cs' and not marks(c) for c in one.creates):
            return
        body = one.node.child_by_field_name('body')
        made = [c for c in walk(body) if c.type == 'object_creation_expression' and base(c.child_by_field_name('type')) == one.short
                or c.type == 'implicit_object_creation_expression' and type_around(c) == one.short]
        if len(made) != 1:
            return
        up = made[0].parent
        while up is not None and up != body:
            if up.type in ('field_declaration', 'property_declaration') and 'static' in marks(up):
                self.found.append((one.name, source.rel, made[0].start_point.row + 1))
                return
            if up.type == 'assignment_expression' and one.held(up.child_by_field_name('left')) in one.static:
                self.found.append((one.name, source.rel, made[0].start_point.row + 1))
                return
            if up.type == 'assignment_expression' and any(  # result = new Only(); instance = result
                    c.type == 'assignment_expression' and one.held(c.child_by_field_name('left')) in one.static
                    and text(c.child_by_field_name('right')) == text(up.child_by_field_name('left')) for c in walk(body)):
                self.found.append((one.name, source.rel, made[0].start_point.row + 1))
                return
            up = up.parent

    def join(self, signs, types, records):
        for owner, rel, line in self.found:
            if owner in types.all:
                add(types.all[owner], 'singleton', owner, rel, line, [owner])


SIGN = SingletonSign
