"""Java Repository: a type of Spring Data from org.springframework.data."""
from ...trees.marks import in_roots
from ._classes import RepositoryBase

SPRING_DATA_SHORTS = {'JpaRepository', 'CrudRepository', 'Repository', 'PagingAndSortingRepository',
                      'QueryByExampleExecutor', 'MongoRepository', 'ReactiveJpaRepository', 'ReactiveCrudRepository'}
SPRING_DATA_ROOTS = ('org.springframework.data',)


class RepositorySign(RepositoryBase):
    def spring(self, direct, types, below, emit):
        spring_bases = set()
        for name in types.all:
            for parent in direct.get(name, ()):
                if parent.rsplit('.', 1)[-1] in SPRING_DATA_SHORTS and in_roots(parent, SPRING_DATA_ROOTS):
                    spring_bases.add(parent)
        if spring_bases:
            # a family, not one base: JpaRepository and Repository of one project are one repository sign
            parts = set()
            for base in sorted(spring_bases):
                parts.update(below(base))
            emit(sorted(spring_bases)[0] if len(spring_bases) == 1 else 'org.springframework.data', parts)
        return spring_bases


SIGN = RepositorySign
