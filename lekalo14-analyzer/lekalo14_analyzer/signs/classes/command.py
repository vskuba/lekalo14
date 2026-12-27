"""Command for Java and C#: a contract with exactly one abstract run method, two or more
implementations with constructor parameters, and an invoker that runs the kept commands
all together, one after another, or a single one set by a method other than the constructor."""
from ...sign_groups import add
from ...trees.class_signs import (LOOPS, Call, bare, field_type_node, function_name,
                                  generic_item, is_abstract_function, resolve, walk)
from ...trees.nodes import base, given, text

DEQUEUE = {'poll', 'Poll', 'Dequeue', 'remove', 'RemoveAt', 'Take', 'pop', 'Pop'}


class CommandSign:
    def __init__(self):
        self.contracts = {}  # class -> set of abstract method names
        self.impls = {}  # class -> (concrete method names, max constructor params)
        self.invokers = {}  # owner -> {contract resolved: first run line}

    def read(self, signs, one, source, space):
        is_interface = signs.language.types_of.get(one.node.type) == 'interface'
        abstract = set()
        concrete = set()
        for function in one.functions:
            if function.type != 'method_declaration':
                continue
            if (is_interface and function.child_by_field_name('body') is None) or is_abstract_function(function):
                abstract.add(function_name(function))
            else:
                concrete.add(function_name(function))
        self.contracts[one.name] = abstract
        self.impls[one.name] = (concrete, max(
            (len(given(f.child_by_field_name('parameters'))) for f in one.creates), default=0))
        if signs.language.types_of.get(one.node.type) != 'class':
            return
        # fields that keep commands: a single contract, or a list/map of them
        keepers = {}
        for field in one.fields:
            node = field_type_node(one, field)
            if node is None:
                continue
            kind, item = generic_item(node)
            word = base(item) if kind != 'other' and item is not None else base(node)
            resolved = resolve(signs, word, source, space)
            if resolved and resolved in signs.language.types:
                keepers[field] = (resolved, kind)
        if not keepers:
            return
        set_fields = set()
        scanned = []
        for function in one.functions:
            if function in one.creates:
                continue
            scanned.append((function, self.collect(function, one, keepers)))
        for function, (found_fields, hits) in scanned:
            set_fields |= found_fields
            for field, hit in hits.items():
                if field in set_fields:
                    resolved = keepers[field][0]
                    if resolved not in self.invokers.setdefault(one.name, {}):
                        self.invokers[one.name][resolved] = hit

    def collect(self, function, one, keepers):
        """(fields set by this method, {field: (line, called name)} for run() with no parameters)."""
        found, hits = set(), {}
        nodes = list(walk(function))
        for node in nodes:
            if node.type == 'assignment_expression':
                left = node.child_by_field_name('left')
                if left is not None and left.type == 'identifier' and text(left) in keepers:
                    found.add(text(left))
                elif left is not None and left.type in ('field_access', 'member_access_expression'):
                    nm = text(left.child_by_field_name('field') or left.child_by_field_name('name'))
                    if nm in keepers:
                        found.add(nm)
            elif node.type in ('method_invocation', 'invocation_expression'):
                call = Call(node)
                if call.name in ('add', 'Add'):
                    held = one.held(call.object, set())
                    if held in keepers:
                        found.add(held)
        # loops first, as before: a run on each part
        for loop in (n for n in nodes if n.type in LOOPS):
            source = loop.child_by_field_name('value') if loop.type == 'enhanced_for_statement' \
                else loop.child_by_field_name('right')
            if source is None:
                continue
            field = one.held(source, set())
            if field not in keepers or field in hits:
                continue
            part = text(loop.child_by_field_name('name') if loop.type == 'enhanced_for_statement'
                        else loop.child_by_field_name('left'))
            if not part:
                continue
            for node in walk(loop.child_by_field_name('body') or loop):
                if node.type in ('method_invocation', 'invocation_expression'):
                    call = Call(node)
                    if call.object is not None and call.object.type == 'identifier' and text(call.object) == part \
                            and not call.args:
                        hits[field] = (node.start_point.row + 1, call.name)
                        break
        # dequeue then run, or run straight on the field, answer unused
        locals_ = {}
        for node in nodes:
            if node.type == 'variable_declarator':
                nm = text(node.child_by_field_name('name'))
                value = node.child_by_field_name('value') or (node.named_children[1] if len(node.named_children) > 1 else None)
                if nm and value is not None and value.type in ('method_invocation', 'invocation_expression'):
                    call = Call(value)
                    if call.name in DEQUEUE:
                        held = one.held(call.object, set())
                        if held in keepers:
                            locals_[nm] = held
            elif node.type == 'expression_statement' and node.named_children:
                inner = node.named_children[0]
                if inner.type in ('method_invocation', 'invocation_expression'):
                    call = Call(inner)
                    if not call.args and call.object is not None:
                        field = None
                        if one.held(call.object, set()) in keepers:
                            field = one.held(call.object, set())
                        elif call.object.type == 'identifier' and text(call.object) in locals_:
                            field = locals_[text(call.object)]
                        elif call.object.type in ('method_invocation', 'invocation_expression'):
                            chained = Call(call.object)
                            if chained.name in DEQUEUE and one.held(chained.object, set()) in keepers:
                                field = one.held(chained.object, set())
                        if field is not None and field not in hits:
                            hits[field] = (node.start_point.row + 1, call.name)
        return found, hits

    def join(self, signs, types, records):
        for contract, abstract in self.contracts.items():
            if contract not in types.all or types.all[contract]['kind'] not in ('interface', 'abstract'):
                continue
            if len(abstract) != 1:
                continue
            run = next(iter(abstract))
            makers = [name for name in types.below(contract)
                      if run in self.impls.get(name, (set(), 0))[0] and self.impls.get(name, (set(), 0))[1] >= 1]
            if len(makers) < 2:
                continue
            invokers = [owner for owner, by_contract in self.invokers.items()
                        if contract in by_contract and by_contract[contract][1] == run]
            if not invokers:
                continue
            line = min(self.invokers[owner][contract][0] for owner in invokers)
            add(types.all[contract], 'command', contract, types.all[contract]['file'], line,
                makers + invokers + [contract])


SIGN = CommandSign
