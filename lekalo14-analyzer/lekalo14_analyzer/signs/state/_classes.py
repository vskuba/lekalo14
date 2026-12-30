"""State for Java and C#: a context holds the state it has and gives it the call of its own method."""
from ...signs.state._join import join_states
from ...trees.class_signs import CREATES, CALLS, Call, bare, calls, base, given, resolve, steps_of, text, type_around, walk


class StateSign:
    def __init__(self):
        self.fields = {}  # class -> field -> (base class, item class, is a collection)
        self.state_calls = []  # (context, family, field, file, line)
        self.state_writes = []  # (writer, target or None, field, assigned class, file, line, writing method)
        self.setters = {}  # context -> method -> field
        self.setter_calls = []  # (writer, target or None, method, assigned class, file, line, calling method)
        self.callers = {}  # class -> method -> {methods that call it on itself}
        self.ctors = {}  # class -> {constructor names}

    def read(self, signs, one, source, space):
        self.fields[one.name] = {
            field: (resolve(signs, kind, source, space),
                    resolve(signs, one.lists.get(field) or one.maps.get(field) or '', source, space),
                    field in one.lists or field in one.maps)
            for field, kind in one.fields.items()
        }
        if signs.language.types_of.get(one.node.type) == 'interface':
            return
        self.ctors[one.name] = {one.short}
        for function in one.functions:
            for call in calls(function):
                if call.on_itself:
                    self.callers.setdefault(one.name, {}).setdefault(call.name, set()).add(text(function.child_by_field_name('name')))
        for function in one.functions:
            if function in one.creates or any(part in source.rel for part in ('/jmh/', '/benchmark/', '/benchmarks/')):
                continue
            self.state_prototype(one, function, source, space, signs)

    @staticmethod
    def access(node):
        if node is not None and node.type in ('field_access', 'member_access_expression'):
            obj = node.child_by_field_name('object') or node.child_by_field_name('expression')
            name = node.child_by_field_name('field') or node.child_by_field_name('name')
            return bare(obj), text(name)
        return None, ''

    def receiver_type(self, node, one, kinds, hidden, full):
        node = bare(node)
        if node is None:
            return None
        if node.type in ('this', 'base', 'super'):
            return one.name
        held = one.held(node, hidden)
        if held and held in one.fields:
            return full(one.fields[held])
        if node.type == 'identifier' and text(node) in kinds:
            return full(kinds[text(node)])
        return self.type_of_field(node, one, kinds, hidden, full)

    def type_of_field(self, node, one, kinds, hidden, full):
        """The type of a field read through another object: `order.customer`."""
        obj, name = self.access(node)
        if obj is not None:
            base_name = self.receiver_type(obj, one, kinds, hidden, full)
            if base_name and base_name in self.fields and name in self.fields[base_name]:
                return self.fields[base_name][name][0]
        return None

    def expr_type(self, node, one, kinds, hidden, full, declared=None):
        node = bare(node)
        if node is None:
            return None
        if node.type in CREATES:
            if node.type == 'object_creation_expression':
                return full(base(node.child_by_field_name('type')))
            return full(type_around(node))
        held = one.held(node, hidden)
        if held and held in one.fields:
            return full(one.fields[held])
        if node.type == 'identifier' and text(node) in kinds:
            return full(kinds[text(node)])
        if node.type == 'identifier' and declared and text(node) in declared:
            return full(declared[text(node)])
        return self.type_of_field(node, one, kinds, hidden, full)

    def state_prototype(self, one, function, source, space, signs):
        """State transitions: the rows join_states() proves."""
        def full(word):
            return resolve(signs, word, source, space)

        own = text(function.child_by_field_name('name'))
        params = given(function.child_by_field_name('parameters'))
        kinds = dict(params)
        steps = steps_of(function)
        hidden = {name for name, _ in params} | {text(c.child_by_field_name('name')) for c in walk(function) if c.type == 'variable_declarator'}
        declared = {}
        for c in walk(function):
            if c.type == 'variable_declarator':
                kind = c.parent.child_by_field_name('type') if c.parent is not None else None
                if kind is not None:
                    declared[text(c.child_by_field_name('name'))] = base(kind)
        rel = source.rel
        for step in steps:
            for node in walk(step):
                if node.type != 'assignment_expression':
                    continue
                left, right = node.child_by_field_name('left'), bare(node.child_by_field_name('right'))
                held = one.held(left, hidden)
                if held and right is not None and right.type == 'identifier' and text(right) in kinds:
                    self.setters.setdefault(one.name, {})[own] = held
        for step in steps:
            for node in walk(step):
                if node.type not in CALLS:
                    continue
                call = Call(node)
                held = one.held(call.object, hidden)
                if held and held in one.fields:
                    of_type = full(one.fields[held])
                    if of_type and held not in one.lists and held not in one.maps:
                        self.state_calls.append((one.name, of_type, held, rel, call.node.start_point.row + 1))
                target = one.name if call.object is None and call.by == 'this' else self.receiver_type(call.object, one, kinds, hidden, full)
                for arg in call.args:
                    assigned = self.expr_type(arg, one, kinds, hidden, full, declared)
                    if assigned:
                        self.setter_calls.append((one.name, target, call.name, assigned, rel, call.node.start_point.row + 1, own))
        for step in steps:
            for node in walk(step):
                if node.type != 'assignment_expression':
                    continue
                left, right = node.child_by_field_name('left'), bare(node.child_by_field_name('right'))
                if left is None:
                    continue
                assigned = self.expr_type(right, one, kinds, hidden, full, declared)
                if not assigned:
                    continue
                held = one.held(left, hidden)
                if held:
                    self.state_writes.append((one.name, one.name, held, assigned, rel, node.start_point.row + 1, own))
                else:
                    obj, field = self.access(left)
                    if obj is not None and field:
                        target = self.receiver_type(obj, one, kinds, hidden, full)
                        self.state_writes.append((one.name, target, field, assigned, rel, node.start_point.row + 1, own))

    def join(self, signs, types, records):
        join_states(self.state_calls, self.state_writes, self.setters, self.setter_calls, types, self.callers, self.ctors)


SIGN = StateSign
