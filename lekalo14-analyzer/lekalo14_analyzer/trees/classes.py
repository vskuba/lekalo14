"""Languages whose code lives in classes: names come from packages or namespaces."""
import re

from .class_signs import ClassSigns
from .language import Language
from .nodes import base, flat, given, has_body, text


class ClassLanguage(Language):
    full_imports = False  # an import names one type in full, so a type from outside is known by its full name

    def __init__(self, root):
        super().__init__(root)
        self.signs = ClassSigns(self)

    def declare(self):
        for source in self.sources:
            self.names(source, source.tree, '')
        self.wide = [one for source in self.sources for one in source.wide if one.startswith('*')]
        self._find_cache = {}  # the types are settled now; a name resolves the same way twice

    def names(self, source, node, space):
        for one in node.named_children:
            kind = one.type
            if kind == 'package_declaration':
                space = source.space = base(one.named_children[-1])
            elif kind == 'import_declaration':
                full = base(next(c for c in one.named_children if c.type in ('scoped_identifier', 'identifier')))
                if any(c.type == 'asterisk' for c in one.children):
                    source.wide.append(full)
                elif not any(c.type == 'static' for c in one.children):
                    source.imports[full.split('.')[-1]] = full
            elif kind == 'using_directive':
                full, alias = base(one.named_children[-1]), one.child_by_field_name('name')
                if alias is not None:
                    source.imports[text(alias)] = full
                else:
                    source.wide.append(('*' if any(c.type == 'global' for c in one.children) else '') + full)
            elif kind == 'file_scoped_namespace_declaration':
                space = source.space = base(one.child_by_field_name('name'))
                self.names(source, one, space)
            elif kind == 'namespace_declaration':
                inner = '.'.join(x for x in (space, base(one.child_by_field_name('name'))) if x)
                source.space = source.space or inner
                self.names(source, one.child_by_field_name('body'), inner)
            elif kind in self.types_of:
                full = '.'.join(x for x in (space, text(one.child_by_field_name('name'))) if x)
                self.spaces.add(space)
                name = full
                if full in self.types:  # the other half of a partial class
                    name = self.at(source, text(one.child_by_field_name('name')))
                else:
                    self.types[full] = full
                    self.kinds[full] = self.types_of[kind]
                source.imports.setdefault('\0' + str(one.start_byte), name)
                body = one.child_by_field_name('body')
                if body is not None:
                    self.names(source, body, full)
            elif kind.startswith('preproc_') or kind in ('declaration_list', 'enum_body_declarations'):
                self.names(source, one, space)

    def find(self, name, source, space):
        """The record of a name as the compiler would find it, the full outside name, or nothing."""
        key = (id(source), space, name)
        if key in self._find_cache:
            return self._find_cache[key]
        result = self._find_uncached(name, source, space)
        self._find_cache[key] = result
        return result

    def _find_uncached(self, name, source, space):
        first = name.split('.')[0]
        whole = source.imports.get(first)
        if whole:
            full = whole + name[len(first):]
            return self.types.get(full, full if self.full_imports else None)
        near = (space or source.space).split('.')
        for i in range(len(near), -1, -1):
            hit = self.types.get('.'.join(near[:i] + [name]))
            if hit:
                return hit
            if self.full_imports and i <= len(source.space.split('.')):
                break
        for one in source.wide + self.wide:
            hit = self.types.get(one.lstrip('*') + '.' + name)
            if hit:
                return hit
        return self.types.get(name)

    def facts(self):
        for source in self.sources:
            # in C# a class may stand outside the namespace of its file
            self.top(source, source.tree, source.space if self.full_imports else '')
            loose = [one for one in source.tree.named_children if one.type == 'global_statement']
            if loose:
                home = self.record(self.at(source), 'module', source)
                home['lines'] = source.tree.end_point.row + 1
                self.take(source, source.space, home, 'top level', loose, None, {}, set())
        self.signs.join(self.records.values())
        return list(self.records.values())

    def top(self, source, node, space):
        for one in node.named_children:
            if one.type in self.types_of:
                self.type(source, one, space)
            elif one.type == 'file_scoped_namespace_declaration':
                space = base(one.child_by_field_name('name'))
                self.top(source, one, space)
            elif one.type == 'namespace_declaration':
                self.top(source, one.child_by_field_name('body'), '.'.join(x for x in (space, base(one.child_by_field_name('name'))) if x))
            elif one.type.startswith('preproc_') or one.type in ('declaration_list', 'enum_body_declarations'):
                self.top(source, one, space)

    def type(self, source, node, space):
        at, name = node.child_by_field_name, source.imports['\0' + str(node.start_byte)]
        kind = self.types_of[node.type]
        marks = [text(c) for one in node.children if one.type in ('modifiers', 'modifier') for c in (one.children if one.type == 'modifiers' else [one])]
        r = self.record(name, 'abstract' if kind == 'class' and 'abstract' in marks else kind, source)
        r['lines'] = node.end_point.row - node.start_point.row + 1
        own = '.'.join(x for x in (space, text(at('name'))) if x)
        if self.types.get(own) != name:
            r['uses'][self.types[own]] = 1
        parents = []
        for one in [at('superclass'), at('interfaces')] + [c for c in node.children if c.type in ('extends_interfaces', 'base_list')]:
            if one is not None:
                rows = one.named_children[0].named_children if one.named_children and one.named_children[0].type == 'type_list' else one.named_children
                parents += [(base(x), one.type) for x in rows if x.type != 'argument_list']
        for word, where in parents:
            full = self.find(word, source, own) or (word if '.' in word or not self.full_imports else None)
            if not full or full == name:
                continue
            as_interface = self.kinds.get(full, 'interface' if re.match(r'I[A-Z]', word.split('.')[-1]) else 'class') == 'interface'
            contract = where == 'super_interfaces' if self.full_imports else as_interface
            (r['impl'] if contract and kind != 'interface' else r['ext']).append(full)
        fields, body = {}, at('body')
        inside = []
        members = list(flat(body)) if body is not None else []
        for one in members:
            if one.type in ('field_declaration', 'constant_declaration'):
                holder = next((c for c in one.named_children if c.type == 'variable_declaration'), one)
                for c in holder.named_children:
                    if c.type == 'variable_declarator':
                        fields[text(c.child_by_field_name('name'))] = base(holder.child_by_field_name('type'))
                inside.append(one)
            elif one.type == 'property_declaration':
                fields[text(one.child_by_field_name('name'))] = base(one.child_by_field_name('type'))
                if not has_body(one):
                    inside.append(one)
            elif one.type in ('static_initializer', 'block', 'enum_constant', 'event_field_declaration', 'enum_member_declaration'):
                inside.append(one)
        if kind != 'interface':
            self.signs.read(node, name, source, own, members, [word for word, _ in parents])
        heads = [c for c in node.children if c.type in ('parameter_list', 'formal_parameters')] or [x for x in [at('parameters')] if x is not None]
        for one in heads:  # class Shop(IStore store), record Pet(String name)
            fields.update({n: t for n, t in given(one)})
            r['ctor'] += [x for x in (self.find(t, source, own) for _, t in given(one)) if x]
            inside.append(one)
        head = [c for c in node.children if c.type in ('modifiers', 'attribute_list', 'superclass', 'super_interfaces', 'extends_interfaces', 'base_list')]
        if head + inside:
            self.take(source, own, r, 'fields', head + inside, None, fields, set(fields))
        for one in members:
            if one.type in self.types_of:
                self.type(source, one, own)
            elif one.type in self.functions and one not in inside:
                called = text(one.child_by_field_name('name')) or text(one.child_by_field_name('operator')) or 'this[]'
                if one.type in ('constructor_declaration', 'compact_constructor_declaration'):
                    called = 'constructor'
                    r['ctor'] += [x for x in (self.find(t, source, own) for _, t in given(one.child_by_field_name('parameters'))) if x]
                if kind == 'interface' and not has_body(one):
                    r['methods'].setdefault(called, 0)
                    self.take(source, own, r, None, [one], one, fields, set(fields))
                else:
                    self.take(source, own, r, called, [one], one, fields, set(fields))
