"""Domain Model for Java and C#: classes a mapper keeps, marked by the mapper itself.

Java: @Entity or @Embeddable (also @MappedSuperclass) of JPA, its import resolved.
C#: the item types of DbSet<T> properties of a DbContext. The name proves nothing.
"""
from ...sign_groups import add
from ...trees.class_signs import generic_arguments
from ...trees.nodes import base
from ._marks import in_roots, parent_words, resolve_word, resolve_words, resolved_marks

JAVA_MARKS = {'Entity', 'Embeddable', 'MappedSuperclass'}
JAVA_ROOTS = ('jakarta.persistence', 'javax.persistence')
EF_ROOTS = ('Microsoft.EntityFrameworkCore',)


class DomainModelSign:
    def __init__(self):
        self.lines = {}  # class -> (file, line)
        self.entities = set()  # Java classes marked by JPA
        self.dbset_items = set()  # C# classes held in a DbSet<T> of a DbContext

    def read(self, signs, one, source, space):
        self.lines[one.name] = (source.rel, one.node.start_point.row + 1)
        if signs.language.types_of.get(one.node.type) != 'class':
            return
        for short, resolved in resolved_marks(signs, one.node, source, space):
            if short in JAVA_MARKS and in_roots(resolved, JAVA_ROOTS):
                self.entities.add(one.name)
                return
        for word in parent_words(one.node):
            if word.rsplit('.', 1)[-1] == 'DbContext' and in_roots(resolve_words(signs, word, source, space), EF_ROOTS):
                self.dbset_items |= self.items_of(signs, one, source, space)
                return

    @staticmethod
    def items_of(signs, one, source, space):
        """The project classes of DbSet<T> properties and fields of this DbContext."""
        found = set()
        for member in one.members:
            if member.type not in ('property_declaration', 'field_declaration'):
                continue
            kind = member.child_by_field_name('type')
            if kind is None or base(kind).rsplit('.', 1)[-1] != 'DbSet':
                continue
            args = generic_arguments(kind)
            if not args:
                continue
            word = base(args[0])
            resolved = resolve_word(signs, word, source, space)
            if resolved and resolved in signs.language.types:
                found.add(resolved)
        return found

    def join(self, signs, types, records):
        for parts, name in ((self.entities, 'Entity'), (self.dbset_items, 'DbSet')):
            parts = {one for one in parts if one in types.all}
            if len(parts) >= 3:
                first = min(parts, key=lambda one: self.lines.get(one, ('', 1 << 30)))
                rel, line = self.lines.get(first, (types.all[first]['file'], 1))
                add(types.all[first], 'domain_model', name, rel, line, parts)


SIGN = DomainModelSign
