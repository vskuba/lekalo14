"""C# Domain Model: the item types of DbSet<T> properties of a DbContext."""
from ...trees.class_signs import generic_arguments
from ...trees.marks import in_roots, parent_words, resolve_word, resolve_words
from ...trees.nodes import base
from ._classes import DomainModelBase

EF_ROOTS = ('Microsoft.EntityFrameworkCore',)


class DomainModelSign(DomainModelBase):
    def __init__(self):
        super().__init__()
        self.dbset_items = set()  # C# classes held in a DbSet<T> of a DbContext

    def read_marks(self, signs, one, source, space):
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
        self.emit(types, 'DbSet', self.dbset_items)


SIGN = DomainModelSign
