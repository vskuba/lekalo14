"""Null object for Java and C#: a contract has abstract methods, a class writes all of them
empty or with a neutral value, a sibling writes the same with work, and the parents have no
ready method that does something."""
from ...sign_groups import add
from ...trees.class_signs import (COLLECTIONS, CREATES, bare, function_name, is_abstract_function, marks,
                                  return_values, short_of, steps_of, walk)
from ...trees.nodes import text



class NullObjectSign:
    def __init__(self):
        self.classes = {}  # class -> {'methods': {name: (kind, line)}, 'has_neutral_return': bool}

    def read(self, signs, one, source, space):
        is_interface = signs.language.types_of.get(one.node.type) == 'interface'
        methods, has_neutral_return = {}, False
        for function in one.functions:
            if function.type not in ('method_declaration', 'property_declaration'):
                continue
            if function.type == 'property_declaration':
                # only an expression-bodied property says what it returns;
                # an auto-property is storage, not work
                if 'static' in marks(function):
                    continue
                arrow = next((c for c in function.named_children if c.type == 'arrow_expression_clause'), None)
                if arrow is None or not arrow.named_children:
                    continue
                name = function_name(function)
                if self.is_neutral(bare(arrow.named_children[0])):
                    methods[name] = ('neutral', function.start_point.row + 1)
                    has_neutral_return = True
                else:
                    methods[name] = ('work', function.start_point.row + 1)
                continue
            name = function_name(function)
            if 'static' in marks(function):
                continue  # a factory of the class itself, not its work
            if (is_interface and function.child_by_field_name('body') is None) or is_abstract_function(function):
                methods[name] = ('abstract', function.start_point.row + 1)
                continue
            arrow = next((c for c in function.named_children if c.type == 'arrow_expression_clause'), None)
            if arrow is not None and arrow.named_children:
                if self.is_neutral(bare(arrow.named_children[0])):
                    methods[name] = ('neutral', function.start_point.row + 1)
                    has_neutral_return = True
                else:
                    methods[name] = ('work', function.start_point.row + 1)
                continue
            steps = [s for s in steps_of(function) if s.type not in ('line_comment', 'block_comment')]
            if not steps:
                methods[name] = ('neutral', function.start_point.row + 1)
            elif len(steps) == 1 and steps[0].type == 'return_statement' and steps[0].named_children \
                    and self.is_neutral(bare(steps[0].named_children[0])):
                methods[name] = ('neutral', function.start_point.row + 1)
                has_neutral_return = True
            else:
                methods[name] = ('work', function.start_point.row + 1)
        self.classes[one.name] = {'methods': methods, 'has_neutral_return': has_neutral_return,
                                  'file': source.rel,
                                  'always_throws': bool(one.creates) and all(
                                      self.always_throws(constructor) for constructor in one.creates)}

    def is_empty(self, name, abstract, types):
        """An implementer whose contract body is all neutral, as inherited."""
        if name not in self.classes or self.classes[name]['always_throws']:
            return False
        kinds = {m: self.effective_kind(name, m, types, set()) for m in abstract}
        return all(kind in ('neutral', 'empty') for kind in kinds.values()) \
            and any(kind == 'neutral' for kind in kinds.values())

    def effective_kind(self, name, method, types, seen):
        """The kind of a method as inherited: own class first, then its parents."""
        if name in seen or name not in self.classes:
            return None
        seen.add(name)
        hit = self.classes[name]['methods'].get(method)
        if hit is not None:
            return hit[0]
        record = types.all.get(name, {})
        for parent in record.get('ext', []) + record.get('impl', []):
            found = self.effective_kind(parent, method, types, seen)
            if found is not None:
                return found
        return None

    @staticmethod
    def always_throws(function):
        """Every path of the constructor throws, so no instance of the class can exist."""
        return any(NullObjectSign.must_throw(step) for step in steps_of(function)
                   if step.type not in ('line_comment', 'block_comment'))

    @staticmethod
    def must_throw(step):
        if step is None:
            return False
        if step.type == 'throw_statement':
            return True
        if step.type == 'block':
            return any(NullObjectSign.must_throw(child) for child in step.named_children)
        if step.type == 'if_statement':
            return NullObjectSign.must_throw(step.child_by_field_name('consequence')) \
                and NullObjectSign.must_throw(step.child_by_field_name('alternative'))
        return False

    @staticmethod
    def is_neutral(node):
        node = bare(node)
        if node is None:
            return False
        if node.type == 'null_literal':
            return True
        if node.type in ('boolean_literal', 'true', 'false'):
            return text(node) == 'false'
        if node.type in ('integer_literal', 'decimal_integer_literal', 'decimal_literal', 'real_literal'):
            return text(node) in ('0', '0.0', '0L', '0m', '0.00')
        if node.type == 'string_literal':
            return text(node) in ('""', "''")
        if node.type == 'this':
            return True
        if node.type == 'default_expression':
            return True
        if node.type in CREATES:
            holder = next((c for c in node.named_children if c.type == 'argument_list'), None)
            holder = next((c for c in node.named_children if c.type == 'argument_list'), None)
            type_node = next((c for c in node.named_children if c.type not in ('argument_list',)), None)
            return holder is not None and not holder.named_children and type_node is not None \
                and short_of(text(type_node)) in COLLECTIONS
        if node.type in ('prefix_unary_expression', 'unary_expression') and node.named_children:
            return text(node) in ('-0', '+0') or NullObjectSign.is_neutral(node.named_children[-1]) \
                and text(node.children[0]) == '-'
        return False

    def join(self, signs, types, records):
        for name, info in self.classes.items():
            if name not in types.all or types.all[name]['kind'] != 'class':
                continue
            if any('test' in seg.lower() for seg in info['file'].replace('\\', '/').split('/')):
                continue
            if info['always_throws']:
                continue  # every constructor throws, so the class has no instances
            if not info['has_neutral_return']:
                continue
            if any(kind == 'work' for kind, _ in info['methods'].values()):
                continue  # a null object does nothing anywhere, not only in the contract
            parents = types.all[name].get('ext', []) + types.all[name].get('impl', [])
            for parent in parents:
                if parent not in types.all or types.all[parent]['kind'] not in ('interface', 'abstract'):
                    continue
                chain = [parent] + types.above(parent)
                abstract = set()
                for ancestor in chain:
                    abstract |= {m for m, (kind, _) in self.classes.get(ancestor, {}).get('methods', {}).items()
                                 if kind == 'abstract'}
                if not abstract or not all(
                        info['methods'].get(m, (None,))[0] in ('neutral', 'empty') for m in abstract):
                    continue
                if any(kind == 'work' for ancestor in chain
                       for kind, _ in self.classes.get(ancestor, {}).get('methods', {}).values()):
                    continue  # a ready method of the parents does something
                siblings = [other for other in types.below(parent) if other != name
                            and all(m in self.classes.get(other, {}).get('methods', {}) for m in abstract)
                            and any(self.classes.get(other, {}).get('methods', {}).get(m, (None,))[0] == 'work'
                                    for m in abstract)]
                if not siblings:
                    continue
                if sum(1 for other in types.below(parent)
                       if self.is_empty(other, abstract, types)) > 2:
                    continue  # a crowd of empties is unfinished samples, not one stand-in
                line = min(line for kind, line in info['methods'].values() if kind == 'neutral')
                add(types.all[name], 'null_object', name, info['file'], line, [parent, name])
                break


SIGN = NullObjectSign
