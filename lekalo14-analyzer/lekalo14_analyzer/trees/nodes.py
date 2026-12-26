"""Small questions to one node of the tree: its text, the name of a type, the chain of names before a call."""
import re

ARITHMETIC = {'+', '-', '*', '/', '%', '+=', '-=', '*=', '/=', '%='}
NAMES = {'identifier', 'type_identifier', 'field_identifier', 'this', 'self', 'base', 'super', 'crate', 'predefined_type', 'primitive_type'}
WRAPS = {'await_expression', 'try_expression', 'parenthesized_expression', 'reference_expression', 'postfix_unary_expression', 'super_interfaces'}
STRINGS = {'string_literal', 'interpolated_string_expression', 'verbatim_string_literal', 'raw_string_literal'}


def text(node):
    return node.text.decode('utf8', 'replace') if node is not None else ''


def base(node):
    """The name of a type without its values inside: List<Pet> -> List, a.b.C -> a.b.C, &mut T -> T."""
    if node is None:
        return ''
    if node.type in NAMES:
        return text(node)
    if node.type in ('scoped_identifier', 'scoped_type_identifier', 'qualified_name'):
        return re.sub(r'<.*', '', text(node), flags=re.S).replace('::', '.').replace(' ', '')
    named = node.child_by_field_name('type') or next((one for one in node.named_children if one.type not in
                                                      ('modifiers', 'mutable_specifier', 'lifetime', 'annotation', 'marker_annotation')), None)
    return base(named)


def chain(node):
    """Names from the first thing to this one: this.owners.findAll().stream() -> this owners findAll stream."""
    if node is None:
        return []
    if node.type in NAMES:
        return [text(node)]
    if node.type in WRAPS:
        return chain(node.named_children[0]) if node.named_children else []
    if node.type in ('object_creation_expression', 'generic_name', 'generic_type'):
        return [base(node).split('.')[-1]]
    at = node.child_by_field_name
    before = at('object') or at('expression') or at('value') or at('function') or at('path') or at('condition')
    if before is None and at('name') is None:
        return []
    name = at('name') or at('field')
    return chain(before) + ([base(name)] if name is not None else [])


def flat(body):
    for one in body.named_children:
        if one.type.startswith('preproc_') or one.type == 'enum_body_declarations':
            yield from flat(one)
        else:
            yield one


def for_tests(node):
    before = node.prev_named_sibling
    return node.type == 'mod_item' and before is not None and before.type == 'attribute_item' and 'test' in text(before)


def has_body(node):
    if node.child_by_field_name('body') is not None:
        return True
    if node.type in ('property_declaration', 'indexer_declaration'):
        value, inner = node.child_by_field_name('value'), node.child_by_field_name('accessors')
        return value is not None and value.type == 'arrow_expression_clause' or \
            inner is not None and any(c.child_by_field_name('body') is not None for c in inner.named_children)
    return False


def given(parameters):
    """(name, type) of every value a function takes, without the object itself."""
    out = []
    for one in parameters.named_children if parameters is not None else []:
        if one.type in ('formal_parameter', 'spread_parameter', 'parameter'):
            named = one.child_by_field_name('name') or one.child_by_field_name('pattern')
            kind = one.child_by_field_name('type')
            if one.type == 'spread_parameter':
                kind, named = one.named_children[-2], one.named_children[-1].child_by_field_name('name')
            out.append((text(named), base(kind)))
    return out


def hole(node):
    """The line of the first place the grammar could not read."""
    while True:
        inner = next((one for one in node.children if one.has_error or one.is_missing), None)
        if inner is None or node.is_error:
            return node.start_point.row + 1
        node = inner


def has_text(node):
    if node is None:
        return False
    if node.type in STRINGS:
        return True
    if node.type in ('binary_expression', 'parenthesized_expression'):
        return any(has_text(one) for one in node.named_children)
    return False
