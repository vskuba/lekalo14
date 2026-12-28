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
        self.by_method = {}  # class -> {method: (made type, line)}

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
        made, by_method = {}, {}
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
            first = None
            for value in returns:
                if value is not None and value.type in CREATES:
                    resolved = resolve(signs, base(value), source, space)
                    if resolved and resolved not in made:
                        made[resolved] = value.start_point.row + 1
                    if resolved and first is None:
                        first = (resolved, value.start_point.row + 1)
                elif value is not None and value.type == 'identifier' and text(value) in locals_:
                    created = locals_[text(value)]
                    resolved = resolve(signs, base(created), source, space)
                    if resolved and resolved not in made:
                        made[resolved] = created.start_point.row + 1
                    if resolved and first is None:
                        first = (resolved, created.start_point.row + 1)
            if first is not None and function_name(function):
                by_method.setdefault(function_name(function), first)
        if made:
            self.made[one.name] = made
        if by_method:
            self.by_method[one.name] = by_method

    def _effective(self, types, name, seen=None, out=None):
        """What a class makes, and what its parents make, the nearest definition first."""
        if seen is None:
            seen, out = set(), {}
        if name in seen or name not in types.all:
            return out
        seen.add(name)
        for method, made in self.by_method.get(name, {}).items():
            out.setdefault(method, made)
        for parent in types.all[name].get('ext', []) + types.all[name].get('impl', []):
            self._effective(types, parent, seen, out)
        return out

    def join(self, signs, types, records):
        single_sets = []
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
            single_sets.append(sorted(makers))
        self._join_split(types, single_sets)

    def _join_split(self, types, single_sets):
        """The split contract: two or more making interfaces, concrete factories answering for
        at least two of them and joined by sharing two or more of them, each making a new object,
        and at least two kinds made differently. One find per family of factories."""
        making = self._making(types)
        if not making:
            return
        capable = self._capable(types, making)
        for group in self._components(capable):
            if self._differing(group, capable, making) < 2:
                continue  # fewer than two kinds differ between the factories
            if group in single_sets:
                continue  # a single interface already gives this find
            naming = self._naming(group, capable, making)
            if naming is not None and naming in types.all:
                add(types.all[naming], 'abstract_factory', naming, types.all[naming]['file'],
                    self._first_line(group, capable), group + [naming])

    def _making(self, types):
        """Making interfaces whose every method gives a type of this project."""
        making = {}
        for contract, abstract in self.contracts.items():
            if contract not in types.all or types.all[contract]['kind'] not in ('interface', 'abstract'):
                continue
            if not abstract or any(not word or is_plain_type(word) or word in ('Object', 'object')
                                   or not resolved or resolved not in types.all
                                   for word, resolved in abstract.values()):
                continue
            making[contract] = abstract
        return making

    def _capable(self, types, making):
        """factory -> {making interface: {method: (made, line)}} for factories answering for
        two or more making interfaces with at least two kinds made by different classes."""
        capable = {}
        for name, record in sorted(types.all.items()):
            if record['kind'] != 'class':
                continue
            effective = self._effective(types, name)
            if not effective:
                continue
            above = set(types.above(name))
            cap = {}
            for interface, methods in making.items():
                if interface not in above:
                    continue
                filtered = {method: made for method, made in effective.items()
                            if method in methods and not self._is_only_self(types, name, made[0])}
                if filtered:
                    cap[interface] = filtered
            if len(cap) < 2:
                continue
            made_classes = {made[0] for rows in cap.values() for made in rows.values()}
            kinds = {methods[method][1] for interface, rows in cap.items()
                     for method in rows for methods in [making[interface]]}
            if len(made_classes) < 2 or len(kinds) < 2:
                continue
            capable[name] = cap
        return capable

    def _is_only_self(self, types, factory, made):
        """A made object that is the factory itself, or an iterator over itself: no kind of its own."""
        if made == factory:
            return True
        return any(short_of(parent) in ('Iterator', 'ListIterator', 'IEnumerator', 'IAsyncEnumerator')
                   for parent in types.above(made))

    def _components(self, capable):
        """Families of factories: two are joined when they share two or more making interfaces.
        Built from one map of a pair of interfaces to the factories having both."""
        parent = {name: name for name in capable}

        def find(name):
            while parent[name] != name:
                parent[name] = parent[parent[name]]
                name = parent[name]
            return name

        by_pair = {}
        for name in sorted(capable):
            interfaces = sorted(capable[name])
            for i, first in enumerate(interfaces):
                for second in interfaces[i + 1:]:
                    by_pair.setdefault((first, second), []).append(name)
        for factories in by_pair.values():
            for other in factories[1:]:
                parent[find(factories[0])] = find(other)
        groups = {}
        for name in sorted(capable):
            groups.setdefault(find(name), []).append(name)
        return sorted((group for group in groups.values() if len(group) >= 2), key=lambda group: group[0])

    def _differing(self, group, capable, making):
        """How many kinds are made by different classes in the family."""
        by_kind = {}
        for factory in group:
            for interface, rows in capable[factory].items():
                for method, made in rows.items():
                    by_kind.setdefault(making[interface][method][1], {}).setdefault(factory, set()).add(made[0])
        return sum(1 for factories in by_kind.values() if len(factories) >= 2
                   and len({tuple(sorted(made)) for made in factories.values()}) >= 2)

    def _naming(self, group, capable, making):
        """The making interface the most factories of the family share, first by name when equal."""
        naming, best = None, -1
        for interface in sorted(making):
            count = sum(1 for factory in group if interface in capable[factory])
            if count > best:
                naming, best = interface, count
        return naming

    def _first_line(self, group, capable):
        """The earliest line on which a factory of the family makes an object."""
        return min(made[1] for factory in group for rows in capable[factory].values() for made in rows.values())


SIGN = AbstractFactorySign
