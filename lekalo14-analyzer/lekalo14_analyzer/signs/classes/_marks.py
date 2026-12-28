"""Marks of a Java or C# node: annotations and attributes, resolved through the imports of the file.

Java puts annotations in `modifiers`, C# puts attributes in `attribute_list`; both name the mark the same way.
A mark counts only when its import says which library it is from: a `Route` of this project is no route of a framework.
"""
from ...trees.class_signs import resolve
from ...trees.nodes import base


def marks_of(node):
    """[(short, raw word)] of the annotations and attributes directly on `node`."""
    found = []
    for child in node.children:
        if child.type == 'modifiers':
            for one in child.children:
                if one.type in ('annotation', 'marker_annotation'):
                    raw = base(one.child_by_field_name('name'))
                    if raw:
                        found.append((raw.rsplit('.', 1)[-1], raw))
        elif child.type == 'attribute_list':
            for one in child.children:
                if one.type == 'attribute':
                    raw = base(one.child_by_field_name('name'))
                    if not raw and one.named_children:
                        raw = base(one.named_children[0])
                    if raw:
                        found.append((raw.rsplit('.', 1)[-1], raw))
    return found


def resolve_words(signs, word, source, space):
    """Every full name `word` could have in this file: its import, then each whole package imported."""
    if not word:
        return []
    if '.' in word:
        return [word]
    found = []
    for candidate in [resolve(signs, word, source, space), source.imports.get(word)]:
        if candidate and candidate not in found:
            found.append(candidate)
    for wide in list(source.wide) + list(getattr(signs.language, 'wide', [])):
        candidate = wide.lstrip('*') + '.' + word
        if candidate not in found:
            found.append(candidate)
    return found


def resolve_word(signs, word, source, space):
    """One full name of `word` as the file imports it: a repository type comes from a repository package."""
    found = resolve_words(signs, word, source, space)
    if not found:
        return None
    for candidate in found:
        if candidate.rsplit('.', 1)[-1] == 'repository':
            return candidate
    return found[0]


def resolved_marks(signs, node, source, space):
    """[(short, list of resolved full names)] of the marks directly on `node`."""
    return [(short, resolve_words(signs, raw, source, space)) for short, raw in marks_of(node)]


def in_roots(resolved, roots):
    """Whether any resolved name lives under one of the roots."""
    if isinstance(resolved, str):
        resolved = [resolved]
    return bool(resolved) and any(candidate == root or candidate.startswith(root + '.') for candidate in resolved for root in roots)


def parent_words(node):
    """The raw type words of a class: superclass, interfaces and the C# base list."""
    words = []
    for child in node.children:
        if child.type in ('superclass', 'super_interfaces', 'extends_interfaces', 'base_list', 'interfaces'):
            for one in child.named_children:
                if one.type == 'type_list':
                    words.extend(base(item) for item in one.named_children)
                else:
                    words.append(base(one))
    return [word for word in words if word]


def is_abstract(one):
    """Whether the class is declared abstract, in either language."""
    for child in one.node.children:
        if child.type in ('modifiers', 'modifier') and any(c.type == 'abstract' for c in (child.children if child.type == 'modifiers' else [child])):
            return True
    return False
