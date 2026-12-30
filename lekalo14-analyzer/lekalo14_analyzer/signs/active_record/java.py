"""Java Active Record: JPA @Entity and the Panache / MyBatis-Plus bases that carry the save."""
from ...trees.marks import in_roots, resolved_marks
from ._classes import ActiveRecordBase

JAVA_SAVE_BASES = {'io.quarkus.hibernate.orm.panache.PanacheEntity',
                   'io.quarkus.hibernate.orm.panache.PanacheEntityBase',
                   'com.baomidou.mybatisplus.extension.activejdbc.Model'}


class ActiveRecordSign(ActiveRecordBase):
    def __init__(self):
        super().__init__()
        self.entities = set()  # Java classes marked @Entity

    def read_marks(self, signs, one, source, space):
        for short, resolved in resolved_marks(signs, one.node, source, space):
            if short == 'Entity' and in_roots(resolved, ('jakarta.persistence', 'javax.persistence')):
                self.entities.add(one.name)
                return

    def join(self, signs, types, records):
        self.emit(types, 'Entity', self.entities & self.self_write)
        by_base = {}
        for name in types.all:
            if types.all[name]['kind'] == 'class':  # the base carries the save
                for above in types.above(name):
                    if above in JAVA_SAVE_BASES:
                        by_base.setdefault(above, set()).add(name)
                        break
        for base_name, parts in sorted(by_base.items()):
            self.emit(types, base_name, parts)


SIGN = ActiveRecordSign
