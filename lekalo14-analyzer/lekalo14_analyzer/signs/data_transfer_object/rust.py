"""Data Transfer Object: three or more types only carry data over a border and hold no work.

A request type of axum Json<T> or actix-web web::Json<T> is the proof; a type with a method
of its own is no carrier, and the crate must be imported, so another Json proves nothing.
"""
from ...trees.rust_signs import add, base, given_nodes, head, module_items, test_marked, text, type_args, uses_crate


class DataTransferObjectSign:
    def __init__(self):
        self.rows = []  # (framework, source, line, record)

    def read(self, signs, source):
        has_axum = uses_crate(source, 'axum')
        has_actix = uses_crate(source, 'actix_web')
        if not has_axum and not has_actix:
            return
        lines = {}
        for one in module_items(source.tree):
            if one.type != 'struct_item' or test_marked(one):
                continue
            name = text(one.child_by_field_name('name'))
            lines[signs.language.at(source, name)] = one.start_point.row + 1
        for one_source, _space, one, _record in signs.functions:
            if one_source is not source or test_marked(one):
                continue
            for _name, kind in given_nodes(one.child_by_field_name('parameters')):
                if kind is None or head(kind) != 'Json':
                    continue
                args = type_args(kind)
                if len(args) != 1:
                    continue
                raw_type = text(kind).replace(' ', '')
                framework = ''
                if has_axum and (raw_type.startswith('Json<') or raw_type.startswith('axum::Json<')):
                    framework = 'axum'
                elif has_actix and (raw_type.startswith('web::Json<') or raw_type.startswith('actix_web::web::Json<')
                                    or raw_type.startswith('Json<')):
                    framework = 'actix-web'
                if not framework:
                    continue
                word = base(args[0])
                record = signs.resolve(word, source, source.space)
                if record not in signs.language.records or record not in signs.structs:
                    continue
                if signs.works(record):
                    continue
                self.rows.append((framework, source, lines.get(record, one.start_point.row + 1), record))

    def join(self, signs, records):
        found = {}
        for framework, source, line, record in self.rows:
            if record not in records:
                continue
            found.setdefault(framework, []).append((source.rel, line, record, source))
        for framework, rows in found.items():
            parts = sorted({record for _rel, _line, record, _source in rows})
            if len(parts) < 3:
                continue
            rows.sort(key=lambda one: (one[0], one[1], one[2]))
            rel, line, record, _source = rows[0]
            add(records[record], 'data_transfer_object', framework, rel, line, parts)


SIGN = DataTransferObjectSign
