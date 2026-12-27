"""Adapter for Java and C#: a class answers for an interface or abstract class of this project
and keeps exactly one foreign object; at least half of its written contract methods hand
parameters over to that object and give back its answer."""
from ...sign_groups import add
from ...trees.class_signs import (Call, bare, field_type_node, function_name, is_plain_type,
                                  resolve, return_type, short_of, walk)
from ...trees.nodes import base, given, text

EXCLUDED = {'InputStream', 'OutputStream', 'Reader', 'Writer', 'PrintWriter', 'PrintStream', 'File', 'Path',
            'Date', 'LocalDate', 'LocalDateTime', 'OffsetDateTime', 'Instant', 'DateTime', 'DateTimeOffset',
            'TimeSpan', 'Logger', 'ILogger', 'Log', 'Exception', 'IOException', 'RuntimeException', 'Error',
            'UUID', 'Guid', 'String', 'string', 'Byte', 'byte', 'Object', 'object', 'int', 'long', 'double',
            'bool', 'boolean', 'char', 'decimal', 'float', 'void'}
COLLECTIONS = {'List', 'Collection', 'Set', 'HashSet', 'SortedSet', 'Queue', 'Stack', 'ArrayDeque', 'Map',
               'Dictionary', 'IDictionary', 'Hashtable', 'SortedMap', 'SortedDictionary', 'ConcurrentMap',
               'ConcurrentDictionary', 'ICollection', 'IList', 'IReadOnlyList', 'IReadOnlyCollection',
               'IEnumerable', 'Iterable', 'ObservableCollection', 'LinkedList', 'PriorityQueue',
               'BlockingQueue', 'ISet', 'ImmutableList', 'ImmutableSet', 'ImmutableMap', 'ImmutableDictionary'}


class AdapterSign:
    def __init__(self):
        # owner -> (file, adaptee field, adaptee word, {method: first hand line}, written methods)
        self.found = {}
        self.abstract_methods = {}  # class -> set of abstract method names

    def read(self, signs, one, source, space):
        is_interface = signs.language.types_of.get(one.node.type) == 'interface'
        self.abstract_methods[one.name] = {
            function_name(f) for f in one.functions if f.type == 'method_declaration'
            and (is_interface and f.child_by_field_name('body') is None or 'abstract' in self.marks(f))}
        if signs.language.types_of.get(one.node.type) != 'class':
            return
        objects = []
        for field in one.fields:
            node = field_type_node(one, field)
            if node is None:
                continue
            word = base(node)
            if not word or is_plain_type(word) or short_of(word) in COLLECTIONS or short_of(word) in EXCLUDED:
                continue
            resolved = resolve(signs, word, source, space)
            if resolved is not None and resolved in signs.language.types:
                continue  # a thing of this project, not a foreign object
            objects.append((field, word))
        if len(objects) != 1:
            return
        field, word = objects[0]
        hands = {}
        written = set()
        for function in one.functions:
            if function in one.creates or function.type == 'property_declaration':
                continue
            written.add(function_name(function))
            line = self.hand_line(function, one, field)
            if line:
                hands[function_name(function)] = line
        if hands:
            self.found[one.name] = (source.rel, field, word, hands, written)

    @staticmethod
    def marks(function):
        words = set()
        for one in function.named_children:
            if one.type in ('modifiers', 'modifier'):
                words.update(text(c) for c in one.named_children)
                words.add(text(one))
        return words

    def hand_line(self, function, one, field):
        params = dict(given(function.child_by_field_name('parameters')))
        if not params:
            return None
        # locals that stand for the adaptee, or for a call on it
        aliases, call_locals = {}, {}
        for node in walk(function):
            if node.type == 'variable_declarator':
                nm = text(node.child_by_field_name('name'))
                value = node.child_by_field_name('value') or (node.named_children[1] if len(node.named_children) > 1 else None)
                if not nm or value is None:
                    continue
                if one.held(value, set()) == field:
                    aliases[nm] = field
                elif value.type in ('method_invocation', 'invocation_expression'):
                    call = Call(value)
                    if self.on_adaptee(call.object, one, field, aliases):
                        call_locals[nm] = True
        for node in walk(function):
            if node.type in ('method_invocation', 'invocation_expression'):
                call = Call(node)
                if self.on_adaptee(call.object, one, field, aliases) and any(
                        a.type == 'identifier' and text(a) in params for a in call.args):
                    if short_of(return_type(function)) == 'void':
                        return node.start_point.row + 1
                    for ret in walk(function):
                        if ret.type == 'return_statement' and ret.named_children:
                            value = bare(ret.named_children[0])
                            if value is not None and value.id == node.id:
                                return node.start_point.row + 1
                            if value is not None and value.type == 'identifier' and text(value) in call_locals:
                                return node.start_point.row + 1
        return None

    @staticmethod
    def on_adaptee(object_node, one, field, aliases):
        if object_node is None:
            return False
        if one.held(object_node, set()) == field:
            return True
        return object_node.type == 'identifier' and object_node.text.decode() in aliases

    def join(self, signs, types, records):
        groups = {}
        for owner, (rel, field, word, hands, written) in self.found.items():
            if owner not in types.all:
                continue
            parents = types.all[owner].get('ext', []) + types.all[owner].get('impl', [])
            if any(short_of(p) == short_of(word) for p in parents):
                continue  # the class has the interface of the kept object itself
            for parent in parents:
                if parent not in types.all or types.all[parent]['kind'] not in ('interface', 'abstract'):
                    continue
                contract = set()
                for name in [parent] + types.above(parent):
                    contract |= self.abstract_methods.get(name, set())
                written_names = [m for m in written if m in contract]
                handed = {m: line for m, line in hands.items() if m in contract}
                if written_names and 2 * len(handed) >= len(written_names):
                    if parent not in groups:
                        groups[parent] = (rel, min(handed.values()), [parent, owner])
                break
        for parent, (rel, line, parts) in groups.items():
            add(types.all[parent], 'adapter', parent, rel, line, parts)


SIGN = AdapterSign
