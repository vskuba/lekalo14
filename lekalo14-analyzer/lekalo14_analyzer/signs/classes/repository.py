"""Repository for Java and C#: classes or interfaces that extend one repository base.

Java: a type of Spring Data (JpaRepository, CrudRepository, Repository, ...) from
org.springframework.data. Both: three or more classes named ...Repository of one base, as in Python.
"""
from ...sign_groups import add
from ._marks import in_roots, parent_words, resolve_word

SPRING_DATA_SHORTS = {'JpaRepository', 'CrudRepository', 'Repository', 'PagingAndSortingRepository',
                      'QueryByExampleExecutor', 'MongoRepository', 'ReactiveJpaRepository', 'ReactiveCrudRepository'}
SPRING_DATA_ROOTS = ('org.springframework.data',)


def is_named(name):
    return name.rsplit('.', 1)[-1].endswith('Repository')


class RepositorySign:
    def __init__(self):
        self.lines = {}  # class -> (file, line)
        self.parents = {}  # class -> [(raw word, source, space)]

    def read(self, signs, one, source, space):
        self.lines[one.name] = (source.rel, one.node.start_point.row + 1)
        self.parents[one.name] = [(word, source, space) for word in parent_words(one.node)]

    def join(self, signs, types, records):
        # direct parents resolved through the imports of each file; the tree of records
        # alone misses a parent named only by a whole-package import
        direct = {}
        for name, rows in self.parents.items():
            direct[name] = [found for word, source, space in rows if (found := resolve_word(signs, word, source, space))]
        children = {}
        for name, parents in direct.items():
            for parent in parents:
                children.setdefault(parent, []).append(name)

        def below(base):
            found, queue, seen = [], [base], {base}
            while queue:
                for child in children.get(queue.pop(), ()):
                    if child not in seen:
                        seen.add(child)
                        queue.append(child)
                        if types.all.get(child, {}).get('kind') in ('class', 'interface'):
                            found.append(child)
            return found

        def emit(base, parts):
            parts = sorted({one for one in parts if one in types.all})
            if len(parts) >= 3:
                first = min(parts, key=lambda one: self.lines.get(one, ('', 1 << 30)))
                rel, line = self.lines.get(first, (types.all[first]['file'], 1))
                add(types.all[first], 'repository', base, rel, line, parts)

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
        for base in sorted(children):
            if base in spring_bases or not is_named(base):
                continue
            ancestors = set()  # the upper base tells of all of them
            queue = list(direct.get(base, ()))
            while queue:
                above = queue.pop()
                if above not in ancestors:
                    ancestors.add(above)
                    queue.extend(direct.get(above, ()))
            if any(is_named(above) for above in ancestors):
                continue
            emit(base, [one for one in below(base) if is_named(one)])


SIGN = RepositorySign
