"""Registry for Java and C#: a map field, one method puts a parameter under a name, another
gives it back by its parameter as the key. The kept thing is an object or a function."""
from ...sign_groups import add
from ...trees.class_signs import (MAP_TYPES, Call, bare, field_type_node, function_name, generic_arguments,
                                  is_plain_type, marks, resolve, short_of, walk)
from ...trees.nodes import base, given, text


class RegistrySign:
    def __init__(self):
        self.found = {}  # owner -> (file, line, [(resolved, word)])
        self.shapes = {}  # class -> (methods count, property count)

    def read(self, signs, one, source, space):
        """Find the map field a writer fills under a key and a getter reads back by it."""
        self.shapes[one.name] = (
            sum(1 for f in one.functions if f.type not in ('constructor_declaration', 'compact_constructor_declaration')),
            sum(1 for m in one.members if m.type in ('field_declaration', 'property_declaration')))
        if signs.language.types_of.get(one.node.type) != 'class':
            return
        maps = self.typed_maps(signs, one, source, space)
        if not maps:
            return
        calls = self.self_calls(one)
        puts, proofs = self.writers(one, maps)
        if not puts:
            return
        self.find_getters(one, source, puts, proofs, calls)

    def typed_maps(self, signs, one, source, space):
        """field -> (value type word, resolved type) for string-keyed maps of named types."""
        maps = {}
        for field in one.fields:
            node = field_type_node(one, field)
            if node is None or short_of(base(node)) not in MAP_TYPES:
                continue
            parts = generic_arguments(node)
            if not self.string_keyed(parts):
                continue
            word = base(parts[1])
            if not self.named_value(word):
                continue
            maps[field] = (word, resolve(signs, word, source, space))
        return maps

    @staticmethod
    def string_keyed(parts):
        """A map reads with a String key: it has two type arguments and the first is one."""
        return len(parts) >= 2 and short_of(base(parts[0])) in ('String', 'string')

    @staticmethod
    def named_value(word):
        """A kept value type: it has a name and is not a plain built-in."""
        return bool(word) and not is_plain_type(word) and word not in ('Object', 'object')

    @staticmethod
    def self_calls(one):
        """method name -> set of methods it calls on itself."""
        calls = {}
        for function in one.functions:
            name = function_name(function)
            calls[name] = {c.name for n in walk(function) if n.type in ('method_invocation', 'invocation_expression')
                           for c in [Call(n)] if c.on_itself}
        return calls

    def writers(self, one, maps):
        """(field -> writer methods, field -> proof entries) for every writer of a kept map."""
        puts, proofs = {}, {}
        for function in one.functions:
            if function in one.creates or 'private' in marks(function):
                continue
            name = function_name(function)
            if not name.lower().startswith(('put', 'register', 'add', 'store', 'with', 'update', 'define', 'map')):
                continue
            params = dict(given(function.child_by_field_name('parameters')))
            locals_ = self.local_values(function)
            for node in walk(function):
                field = self.put_node_field(one, maps, node, params, locals_)
                if field is None:
                    continue
                puts.setdefault(field, []).append(name)
                proofs.setdefault(field, []).append(maps[field][::-1])
        return puts, proofs

    @staticmethod
    def local_values(function):
        """Name -> assigned value node for every local variable and local write in a method."""
        locals_ = {}
        for node in walk(function):
            if node.type == 'variable_declarator':
                nm = text(node.child_by_field_name('name'))
                if nm:
                    locals_[nm] = node.child_by_field_name('value')
            elif node.type == 'assignment_expression':
                left = node.child_by_field_name('left')
                if left is not None and left.type == 'identifier':
                    locals_[text(left)] = node.child_by_field_name('right')
        return locals_

    def put_node_field(self, one, maps, node, params, locals_):
        """The kept map field one node writes into, or None."""
        if node.type in ('method_invocation', 'invocation_expression'):
            return self.call_put_field(one, maps, node, params, locals_)
        if node.type == 'assignment_expression':
            return self.assignment_put_field(one, maps, node, params, locals_)
        return None

    def call_put_field(self, one, maps, node, params, locals_):
        """The kept map field a put call writes a parameter into under a matching key."""
        call = Call(node)
        if call.name not in ('put', 'Put') or len(call.args) < 2:
            return None
        field = one.held(call.object, set())
        if field not in maps:
            return None
        value = call.args[1]
        if value.type == 'identifier' and text(value) in params and self.key_is_name(call.args[0], params, text(value), locals_):
            return field
        return None

    def assignment_put_field(self, one, maps, node, params, locals_):
        """The kept map field an element access assignment writes a parameter into under a matching key."""
        left = node.child_by_field_name('left')
        if left is None or left.type != 'element_access_expression':
            return None
        field = one.held(left.child_by_field_name('expression'), set())
        right = node.child_by_field_name('right')
        if field not in maps or right is None or right.type != 'identifier' or text(right) not in params:
            return None
        key = self.access_key(left)
        if key is not None and self.key_is_name(key, params, text(right), locals_):
            return field
        return None

    def find_getters(self, one, source, puts, proofs, calls):
        """Record the first non-private getter that returns a written map entry by a parameter key."""
        for function in one.functions:
            if function in one.creates or 'private' in marks(function):
                continue
            for node in walk(function):
                if node.type != 'return_statement' or not node.named_children:
                    continue
                field = self.getter_field(one, function, node, puts, calls)
                if field is not None:
                    self.found[one.name] = (source.rel, node.start_point.row + 1, proofs[field])
                    return

    def getter_field(self, one, function, node, puts, calls):
        """The kept field a return statement gives back through a getter, or None."""
        name = function_name(function)
        params = dict(given(function.child_by_field_name('parameters')))
        value = bare(node.named_children[0])
        for field in list(puts):
            if name in puts[field] or self.writes_map(function, one, field):
                continue
            key = self.getter_key(value, one, field, params, function)
            if key is not None and any(p != name for p in puts[field]) and not self.reaches_writer(name, puts[field], calls):
                return field
        return None

    @staticmethod
    def access_key(node):
        """The key expression of field[key] / map[key]: the second named child, unwrapped."""
        if node is None or len(node.named_children) < 2:
            return None
        bracket = node.named_children[1]
        if not bracket.named_children:
            return None
        arg = bracket.named_children[-1]
        if arg.type == 'argument' and arg.named_children:
            arg = arg.named_children[-1]
        return bare(arg)

    @staticmethod
    def key_is_name(expr, params, value_name, locals_):
        """A key is a string parameter, or a name read from the kept thing, or one conversion of those."""
        seen = set()
        def is_name(node):
            node = bare(node)
            if node is None or id(node) in seen:
                return False
            seen.add(id(node))
            if node.type == 'identifier':
                nm = text(node)
                if nm in params:
                    return short_of(params[nm]) in ('String', 'string')
                return nm in locals_ and is_name(locals_[nm])
            if node.type in ('field_access', 'member_access_expression'):
                obj = node.child_by_field_name('object') or node.child_by_field_name('expression')
                return obj is not None and obj.type == 'identifier' and text(obj) == value_name
            if node.type in ('method_invocation', 'invocation_expression'):
                call = Call(node)
                if call.object is not None and call.object.type == 'identifier' and text(call.object) == value_name:
                    return True
                return len(call.args) == 1 and is_name(call.args[0])
            if node.type == 'cast_expression':
                inner = node.child_by_field_name('value') or (node.named_children[-1] if node.named_children else None)
                return is_name(inner)
            if node.type == 'binary_expression':
                return is_name(node.named_children[0]) if node.named_children else False
            return False
        return is_name(expr)

    @staticmethod
    def writes_map(function, one, field):
        for node in walk(function):
            if node.type in ('method_invocation', 'invocation_expression'):
                call = Call(node)
                if one.held(call.object, set()) == field and call.name in ('put', 'Put', 'computeIfAbsent', 'GetOrAdd', 'Remove'):
                    return True
            elif node.type == 'assignment_expression':
                left = node.child_by_field_name('left')
                if left is not None and left.type == 'element_access_expression' \
                        and one.held(left.child_by_field_name('expression'), set()) == field:
                    return True
        return False

    def getter_key(self, value, one, field, params, function):
        """The parameter name when a return gives the entry of `field` by it, or None."""
        if value is not None and value.type in ('method_invocation', 'invocation_expression'):
            call = Call(value)
            if one.held(call.object, set()) == field and call.name in ('get', 'Get', 'getOrDefault', 'GetValueOrDefault') and call.args \
                    and call.args[0].type == 'identifier' and text(call.args[0]) in params:
                return text(call.args[0])
        if value is not None and value.type == 'element_access_expression':
            if one.held(value.child_by_field_name('expression'), set()) == field:
                arg = self.access_key(value)
                if arg is not None and arg.type == 'identifier' and text(arg) in params:
                    return text(arg)
        if value is not None and value.type == 'identifier':
            # C# TryGetValue: the returned local was declared in the out argument of the call
            for node in walk(function):
                if node.type in ('method_invocation', 'invocation_expression'):
                    call = Call(node)
                    if call.name == 'TryGetValue' and one.held(call.object, set()) == field and len(call.args) >= 2 \
                            and call.args[0].type == 'identifier' and text(call.args[0]) in params:
                        for arg in call.args[1:]:
                            if text(arg) == text(value) or text(arg).endswith(' ' + text(value)):
                                return text(call.args[0])
        return None

    @staticmethod
    def reaches_writer(name, writers, calls):
        queue, seen = [name], {name}
        while queue:
            for called in calls.get(queue.pop(), ()):
                if called in writers:
                    return True
                if called not in seen:
                    seen.add(called)
                    queue.append(called)
        return False

    def join(self, signs, types, records):
        for owner, (rel, line, proofs) in self.found.items():
            if owner not in types.all:
                continue
            if not self.real_proof(proofs, types):
                continue
            if any(g['kind'] == 'identity_map' for g in types.all[owner].get('groups', ())):
                continue
            add(types.all[owner], 'registry', owner, rel, line, [owner])

    def real_proof(self, proofs, types):
        for resolved, word in proofs:
            if short_of(word) in ('Runnable', 'Callable', 'Supplier', 'Consumer', 'Function', 'BiConsumer',
                                  'BiFunction', 'Predicate', 'Action', 'Func', 'Delegate'):
                return True
            if resolved in types.all:
                if types.all[resolved]['kind'] == 'interface':
                    return True
                methods, props = self.shapes.get(resolved, (0, 0))
                if methods > 0 or props == 0:
                    return True
                continue
            if resolved or word:
                return True  # a named type from the imports
        return False


SIGN = RegistrySign
