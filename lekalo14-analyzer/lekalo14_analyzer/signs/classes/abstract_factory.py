"""Abstract factory for Java and C#: every abstract method of a contract makes an object,
two or more, of different kinds; two or more classes answer for it, each with its own classes."""
from ...sign_groups import add
from ...trees.class_signs import (CREATES, bare, function_name, is_abstract_function,
                                  is_plain_type, resolve, return_type, return_values, short_of, walk)
from ...trees.nodes import base, text


class AbstractFactorySign:
    def __init__(self):
        self.contracts = {}  # class -> {abstract method: (return word, resolved)}
        self.made = {}  # class -> {made type: first line}

    def read(self, signs, one, source, space):
        is_interface = signs.language.types_of.get(one.node.type) == 'interface'
        abstract = {}
        for function in one.functions:
            if function.type != 'method_declaration':
                continue
            if (is_interface and function.child_by_field_name('body') is None) or is_abstract_function(function):
                word = return_type(function)
                abstract[function_name(function)] = (word, resolve(signs, word, source, space))
        if abstract:
            self.contracts[one.name] = abstract
        if signs.language.types_of.get(one.node.type) != 'class':
            return
        made = {}
        for function in one.functions:
            if function in one.creates or function.type == 'property_declaration':
                continue
            locals_ = {}
            returns = []
            for node in walk(function):
                if node.type == 'variable_declarator' and node.named_children:
                    value = node.child_by_field_name('value') or (node.named_children[1] if len(node.named_children) > 1 else None)
                    if value is not None and value.type in CREATES:
                        locals_[text(node.child_by_field_name('name'))] = value
                elif node.type == 'return_statement' and node.named_children:
                    returns.append(bare(node.named_children[0]))
            for value in returns:
                if value is not None and value.type in CREATES:
                    resolved = resolve(signs, base(value), source, space)
                    if resolved and resolved not in made:
                        made[resolved] = value.start_point.row + 1
                elif value is not None and value.type == 'identifier' and text(value) in locals_:
                    created = locals_[text(value)]
                    resolved = resolve(signs, base(created), source, space)
                    if resolved and resolved not in made:
                        made[resolved] = created.start_point.row + 1
        if made:
            self.made[one.name] = made

    def join(self, signs, types, records):
        for contract, abstract in self.contracts.items():
            if contract not in types.all or types.all[contract]['kind'] not in ('interface', 'abstract'):
                continue
            if not abstract or len(abstract) < 2:
                continue
            kinds = set()
            ok = True
            for word, resolved in abstract.values():
                if not word or is_plain_type(word) or word in ('Object', 'object') or not resolved \
                        or resolved not in types.all:
                    ok = False  # a product is a type of this project, not a plain value type
                    break
                kinds.add(resolved)
            if not ok or len(kinds) < 2:
                continue
            makers, seen_made, lines = [], set(), []
            for maker in types.below(contract):
                made = self.made.get(maker, {})
                if len(made) < 2 or seen_made & set(made):
                    continue
                makers.append(maker)
                seen_made |= set(made)
                lines += list(made.values())
            if len(makers) < 2 or not lines:
                continue
            add(types.all[contract], 'abstract_factory', contract, types.all[contract]['file'],
                min(lines), makers + [contract])


SIGN = AbstractFactorySign
