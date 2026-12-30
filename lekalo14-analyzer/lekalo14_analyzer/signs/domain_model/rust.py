"""Domain Model: three or more types keep the data of the project together with its rules.

A mapper says so itself: diesel derives Queryable, sea-orm derives DeriveEntityModel and sqlx
derives FromRow. The crate must be imported in the file, so a same-named derive or another
library proves nothing.
"""
import re

from ...trees.rust_signs import add, module_items, test_marked, text, uses_crate

DERIVE = re.compile(r'derive\s*\(([^)]*)\)')
MARKS = {
    'diesel': {'Queryable', 'QueryableByName'},
    'sea_orm': {'DeriveEntityModel'},
    'sqlx': {'FromRow'},
}
NAMES = {
    'diesel': 'diesel.Queryable',
    'sea_orm': 'sea_orm.DeriveEntityModel',
    'sqlx': 'sqlx.FromRow',
}


def attrs_of(node):
    out = []
    before = node.prev_named_sibling
    while before is not None and before.type in ('attribute_item', 'line_comment', 'block_comment'):
        if before.type == 'attribute_item':
            out.append(before)
        before = before.prev_named_sibling
    return out


def marks_of(node):
    out = set()
    for attr in attrs_of(node):
        for inside in DERIVE.findall(text(attr)):
            out |= set(re.findall(r'[A-Za-z_][A-Za-z0-9_]*', inside))
    return out


class DomainModelSign:
    def __init__(self):
        self.rows = []  # (mapper, source, line, record)

    def read(self, signs, source):
        imported = {crate for crate in MARKS if uses_crate(source, crate)}
        if not imported:
            return
        for one in module_items(source.tree):
            if one.type != 'struct_item' or test_marked(one):
                continue
            marks = marks_of(one)
            if not marks:
                continue
            name = text(one.child_by_field_name('name'))
            record = signs.language.at(source, name)
            for crate in imported:
                if marks & MARKS[crate]:
                    self.rows.append((crate, source, one.start_point.row + 1, record))

    def join(self, signs, records):
        found = {}
        for crate, source, line, record in self.rows:
            if record not in records:
                continue
            found.setdefault(crate, []).append((source.rel, line, record, source))
        for crate, rows in found.items():
            parts = sorted({record for _rel, _line, record, _source in rows})
            if len(parts) < 3:
                continue
            rows.sort(key=lambda one: (one[0], one[1], one[2]))
            rel, line, record, _source = rows[0]
            add(records[record], 'domain_model', NAMES[crate], rel, line, parts)


SIGN = DomainModelSign
