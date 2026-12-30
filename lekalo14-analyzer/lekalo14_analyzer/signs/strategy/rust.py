"""Strategy: one of several functions is chosen by a key, through a table of the project.

A constant array of key-function pairs, or a map a function fills with three or more functions, is the table.
A function that uses the table by key, or takes entries out of it by a closure call, is the context.
"""
from ...trees.rust_signs import add, base, call_on, closure_params, text, walk

LITERALS = {'string_literal', 'integer_literal', 'boolean_literal', 'float_literal'}


class StrategySign:
    def __init__(self):
        self.tables = []  # (source, space, name, parts)
        self.builders = []  # (full function name, parts)

    def read(self, signs, source):
        for src, space, node in signs.statics:
            if src is not source or node.type not in ('static_item', 'const_item'):
                continue
            value = node.child_by_field_name('value')
            while value is not None and value.type in ('reference_expression', 'parenthesized_expression'):
                value = value.named_children[0] if value.named_children else None
            if value is None or value.type != 'array_expression':
                continue
            pairs = [one for one in value.named_children if one.type == 'tuple_expression']
            if len(pairs) < 3 or not all(len(one.named_children) == 2 and one.named_children[0].type in LITERALS
                                         and one.named_children[1].type in ('identifier', 'scoped_identifier') for one in pairs):
                continue
            parts = {signs.resolve_fn(base(one.named_children[1]), src, space) for one in pairs} - {None}
            if len(parts) < 3:
                continue
            self.tables.append((src, space, text(node.child_by_field_name('name')), parts))
        for src, space, function, record in signs.functions:
            if src is not source:
                continue
            body = function.child_by_field_name('body')
            if body is None:
                continue
            inserts = {}
            for one in walk(body):
                if call_on(one, 'insert'):
                    var = one.child_by_field_name('function').child_by_field_name('value')
                    args = one.child_by_field_name('arguments').named_children
                    if var.type == 'identifier' and len(args) > 1 and args[1].type in ('identifier', 'scoped_identifier'):
                        inserts.setdefault(text(var), set()).add(signs.resolve_fn(base(args[1]), src, space))
            for parts in inserts.values():
                if len(parts - {None}) >= 3:
                    self.builders.append((signs.fn_full(src, function, record), parts - {None}))

    def join(self, signs, records):
        for source, space, name, parts in self.tables:
            for src, _, function, _ in signs.functions:
                body = function.child_by_field_name('body')
                if body is None or not any(x.type == 'identifier' and text(x) == name for x in walk(body)):
                    continue
                for one in walk(body):
                    if one.type == 'call_expression' and one.child_by_field_name('function') is not None \
                            and one.child_by_field_name('function').type == 'parenthesized_expression' \
                            and one.child_by_field_name('function').named_children \
                            and one.child_by_field_name('function').named_children[0].type == 'field_expression' \
                            and text(one.child_by_field_name('function').named_children[0].child_by_field_name('field')) == '1':
                        home = signs.home_record(src, None)
                        if home is not None:
                            add(home, 'strategy', signs.language.at(source) + '.' + name, src.rel,
                                one.start_point.row + 1, parts)
                        break
                else:
                    continue
                break
        for full, parts in self.builders:
            for src, _, function, record in signs.functions:
                body = function.child_by_field_name('body')
                if body is None or not any(call_on(x, 'get') for x in walk(body)):
                    continue
                if any(x.type == 'closure_expression' and any(
                        y.type == 'call_expression' and y.child_by_field_name('function').type == 'identifier'
                        and text(y.child_by_field_name('function')) in closure_params(x)
                        and y.child_by_field_name('arguments').named_children
                        for y in walk(x.child_by_field_name('body') or x))
                       for x in walk(body)):
                    home = signs.home_record(src, record)
                    if home is not None:
                        add(home, 'strategy', full, src.rel, function.start_point.row + 1, parts)
                    break


SIGN = StrategySign
