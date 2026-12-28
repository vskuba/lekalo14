"""Active Record for Java and C#: a class is a row of a table and saves itself.

Java: a class of Panache or MyBatis-Plus (the base carries the save), or an @Entity of JPA
that writes itself. C#: an item of a DbSet<T> of a DbContext that writes itself.
"""
import re

from ...sign_groups import add
from ...trees.class_signs import generic_arguments
from ...trees.nodes import base, text
from ._marks import in_roots, is_abstract, parent_words, resolve_word, resolve_words, resolved_marks

JAVA_SAVE_BASES = {'io.quarkus.hibernate.orm.panache.PanacheEntity',
                   'io.quarkus.hibernate.orm.panache.PanacheEntityBase',
                   'com.baomidou.mybatisplus.extension.activejdbc.Model'}
EF_ROOTS = ('Microsoft.EntityFrameworkCore',)
SELF_WRITE = re.compile(r'\bthis\.(?:persist|delete|save|insert|update)\b|'
                        r'\.(?:persist|merge|save|insert|update|delete|add|remove|attach)\s*\(\s*this\b',
                        re.IGNORECASE)


class ActiveRecordSign:
    def __init__(self):
        self.lines = {}  # class -> (file, line)
        self.entities = set()  # Java classes marked @Entity
        self.dbset_items = set()  # C# classes held in a DbSet<T> of a DbContext
        self.self_write = set()  # classes whose methods write the class itself

    def read(self, signs, one, source, space):
        self.lines[one.name] = (source.rel, one.node.start_point.row + 1)
        if signs.language.types_of.get(one.node.type) != 'class' or is_abstract(one):
            return
        if any(SELF_WRITE.search(text(fn)) for fn in one.functions if fn.child_by_field_name('body') is not None):
            self.self_write.add(one.name)
        for short, resolved in resolved_marks(signs, one.node, source, space):
            if short == 'Entity' and in_roots(resolved, ('jakarta.persistence', 'javax.persistence')):
                self.entities.add(one.name)
                return
        for word in parent_words(one.node):
            last = word.rsplit('.', 1)[-1]
            if last in ('DbContext', 'IdentityDbContext') and (
                    in_roots(resolve_words(signs, word, source, space), EF_ROOTS) or '.' not in word):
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
            resolved = resolve_word(signs, base(args[0]), source, space)
            if resolved and resolved in signs.language.types:
                found.add(resolved)
        return found

    def join(self, signs, types, records):
        entity_parts = {one for one in self.entities & self.self_write if one in types.all}
        if len(entity_parts) >= 3:
            first = min(entity_parts, key=lambda one: self.lines.get(one, ('', 1 << 30)))
            rel, line = self.lines.get(first, (types.all[first]['file'], 1))
            add(types.all[first], 'active_record', 'Entity', rel, line, entity_parts)
        by_base = {}
        for name in types.all:
            if types.all[name]['kind'] == 'class':  # the base carries the save
                for above in types.above(name):
                    if above in JAVA_SAVE_BASES:
                        by_base.setdefault(above, set()).add(name)
                        break
        for base_name, parts in sorted(by_base.items()):
            if len(parts) >= 3:
                first = min(parts, key=lambda one: self.lines.get(one, ('', 1 << 30)))
                rel, line = self.lines.get(first, (types.all[first]['file'], 1))
                add(types.all[first], 'active_record', base_name, rel, line, parts)
        dbset_parts = {one for one in self.dbset_items & self.self_write if one in types.all}
        if len(dbset_parts) >= 3:
            first = min(dbset_parts, key=lambda one: self.lines.get(one, ('', 1 << 30)))
            rel, line = self.lines.get(first, (types.all[first]['file'], 1))
            add(types.all[first], 'active_record', 'DbSet', rel, line, dbset_parts)


SIGN = ActiveRecordSign
