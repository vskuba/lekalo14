"""Singleton: one static holds the only object of its type and one function gives it out.

The static is OnceLock, OnceCell or LazyLock, or a lazy_static declaration. The type must be one of this
project, and exactly one function asks the static for it.
"""
import re

from ...trees.rust_signs import add, base, call_on, head, text, type_args, walk


class SingletonSign:
    def __init__(self):
        self.statics = []  # (source, space, node, static name, type word)
        self.macros = []  # (source, space, node, static name, type word)
        self.rows = []  # (record, full name, file, line)

    def read(self, signs, source):
        for src, space, node in signs.statics:
            if src is not source:
                continue
            kind = head(node.child_by_field_name('type'))
            if kind not in ('OnceLock', 'OnceCell', 'LazyLock'):
                continue
            args = type_args(node.child_by_field_name('type'))
            if args:
                self.statics.append((src, space, node, text(node.child_by_field_name('name')), base(args[0])))
        for src, space, node in signs.macros:
            if src is not source:
                continue
            if base(node.child_by_field_name('macro')).split('.')[-1] != 'lazy_static':
                continue
            for match in re.finditer(r"static\s+([A-Za-z_]\w*)\s*:\s*(?:&'static\s+)?([A-Za-z_][\w:]*)", text(node)):
                self.macros.append((src, space, node, match.group(1), match.group(2)))

    def join(self, signs, records):
        for source, space, node, name, word in self.statics + self.macros:
            found = self.singleton_of(signs, source, space, node, name, word)
            if found is not None:
                full, rel, line = found
                if full in records:
                    add(records[full], 'singleton', full, rel, line, [full])

    def singleton_of(self, signs, source, space, node, name, word):
        full = signs.resolve(word, source, space)
        if not full or full not in signs.language.kinds or full not in signs.language.records:
            return None

        def given(function):
            body = function.child_by_field_name('body')
            if body is None or not any(x.type == 'identifier' and text(x) == name for x in walk(body)):
                return False
            if any(call_on(x, m) and x.child_by_field_name('function').child_by_field_name('value').type == 'identifier'
                   and text(x.child_by_field_name('function').child_by_field_name('value')) == name
                   for x in walk(body) for m in ('get_or_init', 'get_or_insert', 'get')):
                return True
            return any(x.type == 'unary_expression' and text(x.child_by_field_name('operator')) == '*'
                       and x.named_children and x.named_children[0].type == 'identifier' and text(x.named_children[0]) == name
                       for x in walk(body))

        holders = [function for _, _, function, _ in signs.functions if given(function)]
        if len(holders) == 1:
            return full, source.rel, node.start_point.row + 1
        return None


SIGN = SingletonSign
