"""Repository: three or more classes named so extend one base class named so, from this project or from a library."""
from ...sign_groups import add


def is_named(name):
    return name.rpartition('.')[2].endswith('Repository')


class Sign:
    """The Repository sign of Python. The parents are read already, so everything is told when all classes are known."""

    def __init__(self):
        self.lines = {}  # class -> its line

    def read(self, reader, tree, module, rel, resolver):
        self.lines.update((full, node.lineno) for node, full in reader.classes)

    def join(self, records, types):
        for base in sorted(filter(is_named, types.children)):
            if any(map(is_named, types.above(base))):
                continue  # the upper base tells of all of them
            parts = sorted(filter(is_named, types.below(base)))
            if len(parts) >= 3:
                home = types.all.get(base) or types.all[parts[0]]
                add(home, 'repository', base, home['file'], self.lines.get(home['name'], 1), parts)


SIGN = Sign
