"""Iterator for Java and C#: a class extends or implements one walking type of the language."""
from ...sign_groups import join_one_class

WALKS = {'Iterator', 'Iterable', 'ListIterator', 'IEnumerator', 'IEnumerable', 'IAsyncEnumerable', 'IAsyncEnumerator'}


class IteratorSign:
    def __init__(self):
        self.rows = []  # (kind, class, type it must be or None, file, line, names passed on)

    def read(self, signs, one, source, space):
        if signs.language.types_of.get(one.node.type) == 'interface':
            return
        if any(word.split('.')[-1] in WALKS for word in getattr(one, 'parents', ())):
            self.rows.append(('iterator', one.name, None, source.rel, one.node.start_point.row + 1, set()))

    def join(self, signs, types, records):
        join_one_class(self.rows, types, only='iterator')


SIGN = IteratorSign
