"""C# observer: a kept list, and an event that the class declares, raises and some class subscribes to."""
from ...trees.class_signs import Call, bare, walk
from ...trees.nodes import text
from ._classes import ObserverSign as ObserverBase


class ObserverSign(ObserverBase):
    def __init__(self):
        super().__init__()
        self.events = {}  # owner -> {event name: declaration line}
        self.raises = {}  # owner -> {event name: first raise line}
        self.subscribed = set()  # event names some class subscribes with +=

    def read(self, signs, one, source, space):
        if signs.language.types_of.get(one.node.type) != 'class':
            return
        self.scan_events(one, one.name)
        super().read(signs, one, source, space)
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

    def event_groups(self, types, groups):
        for owner, events in self.raises.items():
            if owner not in types.all or owner in groups:
                continue
            if any('test' in seg.lower() for seg in types.all[owner]['file'].replace('\\', '/').split('/')):
                continue  # a test fixture raising an event, not a subject
            for name, line in events.items():
                if name in self.events.get(owner, {}) and name in self.subscribed:
                    groups[owner] = (types.all[owner]['file'], line, {owner})
                    break


SIGN = ObserverSign
