"""Active Record: a type is a row of a table and writes itself.

A mapper says the row: diesel derives Queryable, sea-orm derives DeriveEntityModel or takes a
table, sqlx derives FromRow. The type writes itself by handing the receiver to a write
(`.values(self)`, `.set(self)`) or by calling its own save, insert, update or delete.
"""
import re

from ...trees.rust_signs import add, module_items, test_marked, text, uses_crate
from ..domain_model.rust import attrs_of, marks_of

MARKS = {
    'diesel': {'Queryable', 'QueryableByName'},
    'sea_orm': {'DeriveEntityModel'},
    'sqlx': {'FromRow'},
}
TABLE_ATTR = {
    'diesel': re.compile(r'#\[\s*diesel\s*\(\s*table_name'),
    'sea_orm': re.compile(r'#\[\s*sea_orm\s*\(\s*table\s*='),
}
NAMES = {
    'diesel': 'diesel.Queryable',
    'sea_orm': 'sea_orm.DeriveEntityModel',
    'sqlx': 'sqlx.FromRow',
}
SELF_WRITE = re.compile(r'\.(?:values|set)\s*\(\s*&?\*?self\b|self\.(?:save|insert|update|delete)\s*\(')


class ActiveRecordSign:
    def __init__(self):
        self.rows = []  # (mapper, source, line, record)
        self.writers = set()  # records whose methods write the receiver itself

    def read(self, signs, source):
        imported = {crate for crate in MARKS if uses_crate(source, crate)}
        for info in signs.file_impls.get(source, []):
            for function in info.functions:
                if function.child_by_field_name('body') is not None and SELF_WRITE.search(text(function)):
                    if info.record:
                        self.writers.add(info.record)
        if not imported:
            return
        for one in module_items(source.tree):
            if one.type != 'struct_item' or test_marked(one):
                continue
            name = text(one.child_by_field_name('name'))
            record = signs.language.at(source, name)
            marks = marks_of(one)
            attr_text = '\n'.join(text(attr) for attr in attrs_of(one))
            for crate in imported:
                if marks & MARKS[crate] or (crate in TABLE_ATTR and TABLE_ATTR[crate].search(attr_text)):
                    self.rows.append((crate, source, one.start_point.row + 1, record))

    def join(self, signs, records):
        found = {}
        for crate, source, line, record in self.rows:
            if record in records and record in self.writers:
                found.setdefault(crate, []).append((source.rel, line, record, source))
        for crate, rows in found.items():
            parts = sorted({record for _rel, _line, record, _source in rows})
            if len(parts) < 3:
                continue
            rows.sort(key=lambda one: (one[0], one[1], one[2]))
            rel, line, record, _source = rows[0]
            add(records[record], 'active_record', NAMES[crate], rel, line, parts)


SIGN = ActiveRecordSign
