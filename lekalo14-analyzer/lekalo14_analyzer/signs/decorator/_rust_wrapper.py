"""Reading a wrapper in Rust: a type that holds the trait it implements and passes its own call on."""
from ...trees.rust_signs import EVERYDAY, base, field_root, held, is_self_field, text, walk


def held_of(signs, struct, field, impl):
    """The (kind, word) a field holds for this impl, or None; a generic field counts by its bound."""
    if field not in struct.fields:
        return None
    node = struct.fields[field][0]
    if node.type in ('type_identifier', 'scoped_type_identifier'):
        word = base(node)
        if word in struct.bounds:
            return ('dyn', impl.trait_word) if impl.trait_word in struct.bounds[word] else None
        return 'concrete', word
    return held(node)


def way_of(function, call, field):
    """Always passes the call on: decorator. Creates the object when first needed, or lets the call through
    only on a condition: proxy. Does the work itself on some way and passes it on otherwise: chain."""
    body = function.child_by_field_name('body')
    if body is None:
        return 'decorator'
    for one in walk(body):
        if one.type == 'assignment_expression' and is_self_field(one.child_by_field_name('left'), field):
            return 'proxy'  # the object is made inside, when first needed
    up = call.parent
    while up is not None and up != body:
        if up.type == 'if_expression':
            condition = up.child_by_field_name('condition')
            if condition is not None and any(is_self_field(x, field) for x in walk(condition)):
                return 'chain_of_responsibility'  # if let Some(next) = &self.next
            other = up.child_by_field_name('alternative')
            if other is not None and any(x.type == 'return_statement' for x in walk(up.child_by_field_name('consequence'))) \
                    or other is not None and any(x.type == 'return_statement' for x in walk(other)):
                return 'chain_of_responsibility'  # one way works itself, the other passes on
            return 'proxy'
        if up.type == 'match_expression':
            scrutinee = up.child_by_field_name('condition')
            return 'chain_of_responsibility' if scrutinee is not None and any(is_self_field(x, field) for x in walk(scrutinee)) else 'proxy'
        up = up.parent
    return 'decorator'


def wrapper_kind(signs, impl):
    """(kind, record, trait, file, line) of one wrapper, or None."""
    if not impl.trait_word or impl.trait_key in EVERYDAY:
        return None
    struct = signs.structs.get(impl.record)
    if struct is None or impl.record not in signs.language.records:
        return None
    ways = []  # (kind, field, line), one per method that passes its own call on
    for function in impl.functions:
        own = text(function.child_by_field_name('name'))
        aliases = {}
        for one in walk(function):
            if one.type == 'let_condition' and one.child_by_field_name('pattern') is not None \
                    and one.child_by_field_name('pattern').type == 'tuple_struct_pattern' \
                    and text(one.child_by_field_name('pattern').child_by_field_name('type')) in ('Some', 'Ok'):
                type_child = one.child_by_field_name('pattern').child_by_field_name('type')
                binders = [c for c in one.child_by_field_name('pattern').named_children if c.type == 'identifier'
                           and c.start_byte != type_child.start_byte]
                root = field_root(one.child_by_field_name('value'))
                if binders and root:
                    aliases[text(binders[0])] = root
        for one in walk(function):
            if not (one.type == 'call_expression' and one.child_by_field_name('function') is not None
                    and one.child_by_field_name('function').type == 'field_expression'):
                continue
            chain = one.child_by_field_name('function')
            inner = chain.child_by_field_name('value')
            if text(chain.child_by_field_name('field')) != own:
                continue
            if is_self_field(inner):
                field = text(inner.child_by_field_name('field'))
            elif inner is not None and inner.type == 'identifier' and text(inner) in aliases:
                field = aliases[text(inner)]
            else:
                continue
            held_one = held_of(signs, struct, field, impl)
            if not held_one or not signs.matches_trait(held_one, impl, struct, impl.source, impl.space):
                continue
            ways.append((way_of(function, one, field), field, one.start_point.row + 1))
            break
    if len({field for _, field, _ in ways}) == 1:  # two fields: a node with two sides, not a wrapper
        kind = next(one for one in ('decorator', 'proxy', 'chain_of_responsibility') if one in {way for way, _, _ in ways})
        return kind, impl.record, impl.trait_full, impl.source.rel, ways[0][2]
    return None
