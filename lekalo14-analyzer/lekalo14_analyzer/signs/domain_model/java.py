"""Java Domain Model: @Entity, @Embeddable and @MappedSuperclass of JPA, the import resolved."""
from ...trees.marks import in_roots, resolved_marks
from ._classes import DomainModelBase

JAVA_MARKS = {'Entity', 'Embeddable', 'MappedSuperclass'}
JAVA_ROOTS = ('jakarta.persistence', 'javax.persistence')


class DomainModelSign(DomainModelBase):
    def __init__(self):
        super().__init__()
        self.entities = set()  # Java classes marked by JPA

    def read_marks(self, signs, one, source, space):
        for short, resolved in resolved_marks(signs, one.node, source, space):
            if short in JAVA_MARKS and in_roots(resolved, JAVA_ROOTS):
                self.entities.add(one.name)
                return

    def join(self, signs, types, records):
        self.emit(types, 'Entity', self.entities)


SIGN = DomainModelSign
