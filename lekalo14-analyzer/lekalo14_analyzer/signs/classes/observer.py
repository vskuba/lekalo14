"""Observer for Java and C#: a kept list (or a map of lists) of objects or functions, filled by a
method with its parameter, walked by a method that calls each kept one and uses no answer.

A C# event counts when the class declares it, raises it, and some class of the project subscribes.
"""
from dataclasses import dataclass

from ...sign_groups import add
from ...trees.class_signs import (FUNCTION_SHORTS, LIST_TYPES, MAP_TYPES, Call, LOOPS, bare, field_type_node,
                                  generic_arguments, is_plain_type, resolve, root_name, short_of, walk)
from ...trees.nodes import base, given, text


@dataclass
class ObserverRun:
    """One class being reported: its kept fields, written fields and local copies."""
    one: object
    owner: str
    rel: str
    candidates: dict
    puts: dict
    locals_cache: dict
    read_fields: set


class ObserverSign:
    def __init__(self):
        # (owner, file, line, item resolved or None, called method, enclosing method)
        self.found = []
        self.events = {}  # owner -> {event name: declaration line}
        self.raises = {}  # owner -> {event name: first raise line}
        self.subscribed = set()  # event names some class subscribes with +=

    def read(self, signs, one, source, space):
        """Find the kept fields this class fills and walks to call each kept object."""
        if signs.language.types_of.get(one.node.type) != 'class':
            return
        owner = one.name
        self.scan_events(one, owner)
        candidates = self.candidates(one, signs, source, space)
        if not candidates:
            self.check_events(one)
            return
        locals_cache = {}
        puts = self.put_fields(one, candidates, locals_cache)
        if not puts:
            self.check_events(one)
            return
        scanned = self.scan_functions(one)
        read_fields = self.read_fields(scanned, one, puts, locals_cache)
        run = ObserverRun(one, owner, source.rel, candidates, puts, locals_cache, read_fields)
        self.report(run, scanned)
        self.check_events(one)

    def scan_events(self, one, owner):
        """Event declarations of the class and the subscriptions methods wire up."""
        self.declare_events(one, owner)
        self.wire_subscriptions(one)

    def declare_events(self, one, owner):
        """owner -> event name -> declaration line for every event field of the class."""
        for member in one.members:
            if member.type == 'event_field_declaration':
                holder = next((c for c in member.named_children if c.type == 'variable_declaration'), member)
                for c in holder.named_children:
                    if c.type == 'variable_declarator':
                        self.events.setdefault(owner, {})[text(c.child_by_field_name('name'))] = member.start_point.row + 1

    def wire_subscriptions(self, one):
        """Remember every event name some method subscribes to with +=."""
        for function in one.functions:
            for node in walk(function):
                if node.type == 'assignment_expression' and len(node.children) > 1 and text(node.children[1]) == '+=':
                    name = self.last_name(node.child_by_field_name('left'))
                    if name:
                        self.subscribed.add(name)

    def put_fields(self, one, candidates, locals_cache):
        """field -> parameter type words for every add call of a method into a candidate field."""
        puts = {}
        for function in one.functions:
            if function in one.creates:
                continue
            params = dict(given(function.child_by_field_name('parameters')))
            locals_ = locals_cache.setdefault(id(function), self.locals_from_fields(one, function))
            hidden = set(params) | {text(c.child_by_field_name('name')) for c in walk(function) if c.type == 'variable_declarator'}
            for node in walk(function):
                hit = self.put_at(one, node, params, hidden, locals_)
                if hit is None or hit[0] not in candidates:
                    continue
                puts.setdefault(hit[0], []).append(hit[1])
        return puts

    def put_at(self, one, node, params, hidden, locals_):
        """(field, parameter type word) when a call adds a parameter to a kept field, or None."""
        if node.type not in ('method_invocation', 'invocation_expression'):
            return None
        call = Call(node)
        if call.name not in ('add', 'Add'):
            return None
        field = self.put_field(one, call.object, hidden, locals_)
        if not (call.args and call.args[0].type == 'identifier' and text(call.args[0]) in params):
            return None
        return field, params[text(call.args[0])]

    def scan_functions(self, one):
        """Every method with its loops and forEach calls, in method order."""
        scanned = []
        for function in one.functions:
            if function in one.creates:
                continue
            loops, for_each = [], []
            for node in walk(function):
                if node.type in LOOPS:
                    loops.append(node)
                elif node.type in ('method_invocation', 'invocation_expression'):
                    call = Call(node)
                    if call.name in ('forEach', 'ForEach') and call.args:
                        for_each.append((node, call))
            scanned.append((function, loops, for_each))
        return scanned

    def read_fields(self, scanned, one, puts, locals_cache):
        """The kept fields whose loops are read, not pure notify loops."""
        read_fields = set()
        for function, loops, _ in scanned:
            for loop in loops:
                field = self.loop_field(one, loop, function, locals_cache)
                if field in puts and not self.pure_notify(loop):
                    read_fields.add(field)
        return read_fields

    def report(self, run, scanned):
        """Record the observer finds for each method's loops and forEach calls."""
        for function, loops, for_each in scanned:
            enclosing = text(function.child_by_field_name('name'))
            self.report_loops(run, function, loops, enclosing)
            self.report_for_each(run, for_each, enclosing)

    def report_loops(self, run, function, loops, enclosing):
        """The first pure notify loop over a written field, if any, as one find."""
        for loop in loops:
            field = self.loop_field(run.one, loop, function, run.locals_cache)
            if field not in run.puts or field in run.read_fields:
                continue
            hit = self.notify_call(loop)
            if hit:
                self.found.append((run.owner, run.rel, hit[0].start_point.row + 1, run.candidates[field], hit[1], enclosing))
                break

    def report_for_each(self, run, for_each, enclosing):
        """The first forEach lambda that only calls the part, if any, as one find."""
        for node, call in for_each:
            field = run.one.held(call.object, set()) if call.object is not None else None
            if field in run.puts and field not in run.read_fields:
                hit = self.foreaach_call(call.args[0])
                if hit:
                    self.found.append((run.owner, run.rel, node.start_point.row + 1, run.candidates[field], hit, enclosing))
                    break

    def check_events(self, one):
        declared = self.events.get(one.name, {})
        if not declared:
            return
        for function in one.functions:
            for node in walk(function):
                if node.type not in ('method_invocation', 'invocation_expression'):
                    continue
                call = Call(node)
                hit = None
                if call.object is None and call.name in declared:
                    hit = call.name
                elif call.name == 'Invoke' and call.object is not None and self.last_name(call.object) in declared:
                    hit = self.last_name(call.object)
                if hit and hit not in self.raises.setdefault(one.name, {}):
                    self.raises[one.name][hit] = node.start_point.row + 1

    @staticmethod
    def last_name(node):
        """The last name of a member access: publisher.Changed -> Changed."""
        node = bare(node)
        if node is None:
            return None
        if node.type in ('field_access', 'member_access_expression'):
            return text(node.child_by_field_name('field') or node.child_by_field_name('name'))
        if node.type == 'identifier':
            return text(node)
        return None

    def candidates(self, one, signs, source, space):
        """field -> resolved item type (or None) for list / map-of-lists fields of objects or functions."""
        out = {}
        for field in one.fields:
            node = field_type_node(one, field)
            if node is None:
                continue
            parts = generic_arguments(node)
            if not parts:
                continue
            kind = short_of(base(node))
            item = None
            if kind in LIST_TYPES:
                item = parts[0] if parts else None
            elif kind in MAP_TYPES:
                if len(parts) >= 2 and short_of(base(parts[1])) in LIST_TYPES:
                    inner = generic_arguments(parts[1])
                    item = inner[0] if inner else None
            if item is None:
                continue
            word = base(item)
            if not word or is_plain_type(word) or word in ('Object', 'object'):
                continue
            out[field] = resolve(signs, word, source, space)
        return out

    @staticmethod
    def locals_from_fields(one, function):
        out = {}
        for node in walk(function):
            if node.type == 'variable_declarator':
                name = text(node.child_by_field_name('name'))
                field = one.held(node.child_by_field_name('value'), ()) if name else None
                if name and field:
                    out[name] = field
                elif name:
                    out.pop(name, None)
            elif node.type == 'assignment_expression':
                left, right = node.child_by_field_name('left'), node.child_by_field_name('right')
                if left is not None and left.type == 'identifier':
                    field = one.held(right, ()) if right is not None else None
                    if field:
                        out[text(left)] = field
                    else:
                        out.pop(text(left), None)
        return out

    def put_field(self, one, object_node, hidden, locals_):
        """The kept field a call goes on: directly, through a local copy, or through field[key]."""
        if object_node is None:
            return None
        held = one.held(object_node, hidden)
        if held:
            return held
        if object_node.type == 'identifier' and text(object_node) in locals_:
            return locals_[text(object_node)]
        # field[key].add(...), field.get(key).add(...)
        root = root_name(object_node)
        if root and root in one.fields and root not in hidden:
            return root
        return None

    def loop_field(self, one, loop, function, locals_cache=None):
        """The kept field a loop walks: the field itself, a local copy, or one list inside a map."""
        source = loop.child_by_field_name('value') if loop.type == 'enhanced_for_statement' else loop.child_by_field_name('right')
        if source is None:
            return None
        locals_ = locals_cache.setdefault(id(function), self.locals_from_fields(one, function)) if locals_cache else self.locals_from_fields(one, function)
        if source.type == 'identifier' and text(source) in locals_:
            return locals_[text(source)]
        held = one.held(source, set())
        if held:
            return held
        root = root_name(source)
        if root and root in one.fields:
            return root
        return None

    @staticmethod
    def pure_notify(loop):
        """Every call on the loop part is a statement of its own, and the part is used only as a receiver."""
        part = text(loop.child_by_field_name('name') if loop.type == 'enhanced_for_statement' else loop.child_by_field_name('left'))
        body = loop.child_by_field_name('body')
        if body is None or not part:
            return False
        if any(n.type in ('return_statement', 'break_statement', 'continue_statement') for n in walk(body)):
            return False
        direct = {id(n.named_children[0]) for n in walk(body) if n.type == 'expression_statement' and n.named_children}
        uses = receivers = 0
        for node in walk(body):
            if node.type == 'identifier' and text(node) == part:
                uses += 1
            if node.type in ('method_invocation', 'invocation_expression'):
                call = Call(node)
                is_part = (call.object is not None and call.object.type == 'identifier' and text(call.object) == part) \
                    or (call.object is None and call.name == part)
                if is_part:
                    receivers += 1
                    if id(node) not in direct:
                        return False
        return receivers > 0 and uses == receivers

    def notify_call(self, loop):
        part = text(loop.child_by_field_name('name') if loop.type == 'enhanced_for_statement' else loop.child_by_field_name('left'))
        body = loop.child_by_field_name('body')
        if body is None or not part or not self.pure_notify(loop):
            return None
        for node in walk(body):
            if node.type in ('method_invocation', 'invocation_expression'):
                call = Call(node)
                if (call.args or self.is_function_call(call, part)) and \
                        ((call.object is not None and call.object.type == 'identifier' and text(call.object) == part) \
                        or (call.object is None and call.name == part)):
                    return node, call.name
        return None

    @staticmethod
    def is_function_call(call, part):
        # a kept function is called as it is, with no argument: the function itself is the news
        return call.object is not None and call.object.type == 'identifier' and text(call.object) == part \
            and call.name in ('run', 'accept', 'apply', 'invoke', 'call', 'get', 'test')

    def foreaach_call(self, argument):
        """The called method when a forEach lambda only calls the part, or None."""
        if argument is None or argument.type != 'lambda_expression':
            return None
        params = {text(c) for c in walk(argument.child_by_field_name('parameters')) if c.type in ('identifier', 'implicit_parameter')}
        if len(params) != 1:
            return None
        part = next(iter(params))
        body = argument.child_by_field_name('body')
        if body is None:
            return None
        if body.type in ('method_invocation', 'invocation_expression'):
            call = Call(body)
            if (call.args or self.is_function_call(call, part)) and call.object is not None \
                    and call.object.type == 'identifier' and text(call.object) == part:
                return call.name
            if (call.args or self.is_function_call(call, part)) and call.object is None and call.name == part:
                return part
            return None
        if body.type == 'block' and len(body.named_children) == 1 and body.named_children[0].type == 'expression_statement' \
                and body.named_children[0].named_children:
            inner = body.named_children[0].named_children[0]
            if inner.type in ('method_invocation', 'invocation_expression'):
                call = Call(inner)
                if call.args and call.object is not None and call.object.type == 'identifier' and text(call.object) == part:
                    return call.name
        return None

    def join(self, signs, types, records):
        groups = {}
        for owner, rel, line, item, called, enclosing in self.found:
            if owner not in types.all or called == enclosing:
                continue
            if item in types.all and types.all[item]['kind'] not in ('interface', 'abstract'):
                continue  # a concrete class is a child, not an unknown subscriber
            parts = {owner}
            if item and item in types.all and (types.all[item]['kind'] in ('interface', 'abstract') or types.children.get(item)):
                parts |= set(types.below(item))
            if owner not in groups:
                groups[owner] = (rel, line, set(parts))
            else:
                groups[owner] = (groups[owner][0], groups[owner][1], groups[owner][2] | parts)
        for owner, events in self.raises.items():
            if owner not in types.all or owner in groups:
                continue
            if any('test' in seg.lower() for seg in types.all[owner]['file'].replace('\\', '/').split('/')):
                continue  # a test fixture raising an event, not a subject
            for name, line in events.items():
                if name in self.events.get(owner, {}) and name in self.subscribed:
                    groups[owner] = (types.all[owner]['file'], line, {owner})
                    break
        for owner, (rel, line, parts) in groups.items():
            add(types.all[owner], 'observer', owner, rel, line, parts)


SIGN = ObserverSign
