"""How design patterns look in the words of Java and C#.

One reader for both: the grammars name the same things a little differently, `Call` and the small questions below hide it.
The signs are the twins of signs_php.php and signs_py.py; sign_groups.py proves and joins them.
"""
import re

from .nodes import base, given, text
from ..sign_groups import Types, one_name_per_class
from ..signs import signs_of

CALLS = {'method_invocation', 'invocation_expression'}
CREATES = {'object_creation_expression', 'implicit_object_creation_expression'}
LOOPS = {'enhanced_for_statement', 'foreach_statement'}
KEPT = re.compile(r'get|getIfPresent|getOrDefault|TryGetValue')


def walk(node):
    queue, seen = [node], set()
    pop = queue.pop
    while queue:
        one = pop()
        if one.id in seen:  # a ?. chain names its own invocation as the object
            continue
        seen.add(one.id)
        yield one
        queue.extend(reversed(one.named_children))


def bare(node):
    while node is not None and node.type in ('parenthesized_expression', 'await_expression', 'postfix_unary_expression') and node.named_children:
        node = node.named_children[0]
    return node


class Call:
    """object.name(args), or name(args) with no object."""

    def __init__(self, node):
        self.node, at = node, node.child_by_field_name
        self.object, self.by = None, ''  # by: this, base or super, when the object is a word
        if node.type == 'method_invocation':
            self.name, self.object = text(at('name')), bare(at('object'))
        else:
            function = at('function')
            self.name = base(function.child_by_field_name('name') or function)
            if function.type == 'member_access_expression':
                self.object = bare(function.child_by_field_name('expression'))
                self.by = '' if self.object is not None else text(function.children[0])
            elif function.type == 'member_binding_expression':  # held?.name()
                outer = node.parent
                while outer is not None and outer.type != 'conditional_access_expression':
                    outer = outer.parent
                self.object = bare(outer.child_by_field_name('condition')) if outer is not None else None
        if self.object is not None and self.object.type in ('this', 'super', 'base'):
            self.by, self.object = text(self.object), None
        rows = at('arguments')
        self.args = [bare(one.named_children[-1] if one.type == 'argument' and one.named_children else one) for one in rows.named_children] if rows is not None else []
        self.on_itself = self.object is None and self.by in ('', 'this')


class Reference:
    def __init__(self, name):
        self.name = name


def calls(node):
    return [Call(one) for one in walk(node) if one.type in CALLS]


def marks(node):
    return {text(word) for one in node.children if one.type in ('modifiers', 'modifier') for word in (one.children if one.type == 'modifiers' else [one])}


PLAIN_SHORTS = {'byte', 'short', 'int', 'long', 'float', 'double', 'boolean', 'char', 'void',
                'String', 'string', 'bool', 'decimal', 'sbyte', 'uint', 'ulong', 'ushort', 'object', 'dynamic',
                'var', 'null', 'true', 'false', 'BigDecimal', 'BigInteger'}
MAP_TYPES = {'Map', 'Dictionary', 'IDictionary', 'Hashtable', 'SortedMap', 'SortedDictionary',
             'ConcurrentMap', 'ConcurrentDictionary', 'ImmutableMap', 'ImmutableDictionary', 'HashMap',
             'TreeMap', 'LinkedHashMap', 'ConcurrentHashMap', 'WeakHashMap', 'IdentityHashMap', 'EnumMap'}
LIST_TYPES = {'List', 'Collection', 'Set', 'HashSet', 'SortedSet', 'Queue', 'Stack', 'ArrayDeque',
              'ICollection', 'IList', 'IReadOnlyList', 'IReadOnlyCollection', 'IEnumerable', 'Iterable',
              'ObservableCollection', 'LinkedList', 'PriorityQueue', 'BlockingQueue', 'Array', 'ISet',
              'ImmutableList', 'ImmutableSet', 'ImmutableCollection', 'ArrayList', 'Vector',
              'CopyOnWriteArrayList', 'TreeSet'}
FUNCTION_SHORTS = {'Runnable', 'Callable', 'Supplier', 'Consumer', 'Function', 'BiConsumer', 'BiFunction',
                   'Predicate', 'Action', 'Func', 'Predicate', 'EventHandler', 'Delegate'}
COLLECTIONS = LIST_TYPES | MAP_TYPES  # every list, set, map and queue type of Java and C#


def short_of(type_text):
    """The last name of a type: Map<String, X> -> Map, com.x.Foo -> Foo."""
    if not type_text:
        return ''
    return re.sub(r'<.*', '', type_text, flags=re.S).replace('::', '.').split('.')[-1].strip().rstrip('?').strip()


def is_plain_type(type_text):
    return short_of(type_text) in PLAIN_SHORTS


def return_type(function):
    """The base name of a function's declared answer, or '' when it has none."""
    node = function.child_by_field_name('return_type')
    if node is not None:
        return base(node)
    name = function.child_by_field_name('name')
    for one in function.named_children:
        if name is not None and one.id == name.id:
            break
        if one.type in ('modifiers', 'modifier', 'annotation', 'attribute_list', 'generic_parameter_clause'):
            continue
        return base(one)
    return ''


def function_name(function):
    return text(function.child_by_field_name('name')) or text(function.child_by_field_name('operator'))


def is_abstract_function(function):
    return 'abstract' in marks(function)


def arrow_value(function):
    """The expression of a C# `=>` body, or None for a block body."""
    clause = next((one for one in function.named_children if one.type == 'arrow_expression_clause'), None)
    if clause is None or not clause.named_children:
        return None
    return bare(clause.named_children[0])


def return_values(function):
    """Every value a function returns, including a `=>` body."""
    value = arrow_value(function)
    if value is not None:
        return [value]
    out = []
    for one in walk(function):
        if one.type == 'return_statement' and one.named_children:
            out.append(bare(one.named_children[0]))
    return out


def generic_arguments(type_node):
    """The argument nodes of a generic type: List<X> -> [X node]."""
    if type_node is None:
        return []
    for one in walk(type_node):
        if one.type in ('type_arguments', 'type_argument_list'):
            return list(one.named_children)
    return []


def generic_item(type_node):
    """(kind, item node) for a collection type: 'list' -> the item, 'map' -> the value (or the item of a list value)."""
    if type_node is None:
        return 'other', None
    kind = short_of(base(type_node))
    parts = generic_arguments(type_node)
    if not parts:
        return 'other', None
    if kind in MAP_TYPES:
        if len(parts) < 2:
            return 'map', None
        value = parts[1]
        if short_of(base(value)) in LIST_TYPES:
            inner = generic_arguments(value)
            return 'map', inner[0] if inner else None
        return 'map', value
    if kind in LIST_TYPES:
        return 'list', parts[0]
    return 'other', None


def field_type_node(one, name):
    """The declared type node of a field of OneClass `one`, or None."""
    cache = one.__dict__.setdefault('_field_types', {})
    if name in cache:
        return cache[name]
    found = None
    for member in one.members:
        if member.type == 'field_declaration':
            holder = next((c for c in member.named_children if c.type == 'variable_declaration'), member)
            if any(text(c.child_by_field_name('name')) == name for c in holder.named_children if c.type == 'variable_declarator'):
                found = holder.child_by_field_name('type')
                break
        elif member.type == 'property_declaration':
            if text(member.child_by_field_name('name')) == name:
                found = member.child_by_field_name('type')
                break
    if found is None:
        for child in one.node.children:
            if child.type in ('parameter_list', 'formal_parameters'):
                for param in child.named_children:
                    if param.type in ('formal_parameter', 'parameter') and text(param.child_by_field_name('name') or param.child_by_field_name('pattern')) == name:
                        found = param.child_by_field_name('type')
                        break
                if found is not None:
                    break
    cache[name] = found
    return found


def resolve(signs, word, source, space):
    return signs.language.find(word, source, space) if word else None


def is_project(signs, resolved):
    return bool(resolved) and resolved in signs.language.types


def contains_identifier(node, names):
    return node is not None and any(one.type == 'identifier' and text(one) in names for one in walk(node))


def item_type(node):
    """The type of the things in a list: List<Part>, Part[]; or of the values of a map."""
    if node is None:
        return '', False
    if node.type == 'nullable_type':
        return item_type(node.named_children[0])
    if node.type == 'array_type':
        return base(node.child_by_field_name('element') or node.child_by_field_name('type') or node.named_children[0]), False
    rows = next((one for one in walk(node) if one.type in ('type_arguments', 'type_argument_list')), None)
    if rows is None or not rows.named_children:
        return '', False
    last = rows.named_children[-1]
    if last.type == 'wildcard' and last.named_children:
        last = last.named_children[-1]
    return base(last), len(rows.named_children) == 2


def value_of(declarator):
    """What a variable gets at once."""
    value = declarator.child_by_field_name('value')
    if value is None and len(declarator.named_children) > 1 and declarator.type == 'variable_declarator':
        value = declarator.named_children[-1]
    if value is not None and value.type == 'equals_value_clause':
        value = value.named_children[-1]
    return bare(value)


class OneClass:
    """The signs one class shows."""

    def __init__(self, node, name, members, kind_of):
        self.node, self.name, self.members = node, name, members
        self.fields, self.lists, self.maps, self.how = {}, {}, {}, {}  # field -> type; how: given, set or late
        self.static = set()
        self.short = text(node.child_by_field_name('name'))
        self.functions = [one for one in members if one.type in kind_of.functions]
        self.creates = [one for one in self.functions if one.type in ('constructor_declaration', 'compact_constructor_declaration')]
        self.learn_fields()

    def learn_fields(self):
        for one in self.members:
            if one.type == 'field_declaration':
                holder = next((c for c in one.named_children if c.type == 'variable_declaration'), one)
                kind = holder.child_by_field_name('type')
                for c in holder.named_children:
                    if c.type == 'variable_declarator':
                        self.field(text(c.child_by_field_name('name')), kind, marks(one), value_of(c))
            elif one.type == 'property_declaration':
                self.field(text(one.child_by_field_name('name')), one.child_by_field_name('type'), marks(one), one.child_by_field_name('value'))
        for one in self.node.children:  # class Shop(IStore store), record Pair(Shape one)
            if one.type in ('parameter_list', 'formal_parameters'):
                for c in one.named_children:
                    kind = c.child_by_field_name('type')
                    if kind is not None:
                        self.field(text(c.child_by_field_name('name')), kind, {'readonly'}, None)
        for function in self.functions:
            taken = dict(given(function.child_by_field_name('parameters')))
            for one in walk(function):
                if one.type != 'assignment_expression':
                    continue
                left, right = one.child_by_field_name('left'), bare(one.child_by_field_name('right'))
                held = self.held(left, () if text(left).startswith('this') else taken)
                if held is None and left.type in ('field_access', 'member_access_expression'):  # one.next = two, both of this class
                    name = text(left.child_by_field_name('field') or left.child_by_field_name('name'))
                    if self.fields.get(name) == self.short and right is not None and right.type == 'identifier':
                        self.how.setdefault(name, 'set')
                if held is None or right is None:
                    continue
                if function in self.creates:
                    if text(right).split(' ')[0] in taken or right.type in ('binary_expression', *CREATES):
                        self.how[held] = 'given'
                elif right.type in CREATES or right.type in CALLS and self.how.get(held) is None:
                    self.how.setdefault(held, 'late')
                elif right.type == 'identifier' and text(right) in taken:
                    self.how.setdefault(held, 'set')

    def field(self, name, kind, words, value):
        if 'static' in words:
            self.static.add(name)
        self.fields[name] = base(kind)
        item, is_map = item_type(kind)
        if item:
            (self.maps if is_map else self.lists)[name] = item
        if words & {'final', 'readonly'} and value is None:
            self.how[name] = 'given'

    def held(self, node, hidden=()):
        """The name of the field a node is, when nothing in the function hides it."""
        node = bare(node)
        if node is None:
            return None
        if node.type == 'identifier':
            return text(node) if text(node) in self.fields and text(node) not in hidden else None
        if node.type in ('field_access', 'member_access_expression') and text(node.children[0]) == 'this':
            name = text(node.child_by_field_name('field') or node.child_by_field_name('name'))
            return name if name in self.fields else None
        return None

    def root(self, node, hidden):
        """The field at the beginning of field.stream().filter(…)."""
        seen = set()
        while node is not None:
            held = self.held(node, hidden)
            if held or node.type not in CALLS:
                return held
            if node.id in seen:  # a ?. chain names its own invocations as the objects
                return None
            seen.add(node.id)
            node = Call(node).object
        return None


def steps_of(function):
    body = function.child_by_field_name('body')
    if body is None:
        body = next((one for one in function.named_children if one.type == 'arrow_expression_clause'), None)
    return list(body.named_children) if body is not None else []


def root_name(node):
    """The first name of a chain: this.owner.find() -> this."""
    node = bare(node)
    while node is not None and node.type != 'identifier':
        if node.type in ('field_access', 'member_access_expression'):
            node = bare(node.child_by_field_name('object') or node.child_by_field_name('expression'))
        elif node.type in ('element_access_expression', 'array_access'):
            node = bare(node.child_by_field_name('expression') or node.child_by_field_name('array'))
        elif node.type in CALLS:
            node = Call(node).object
        else:
            return None
    return text(node) if node is not None else None


class ClassSigns:
    """Collects the signs of all classes, then joins them."""

    def __init__(self, language):
        self.language = language
        self.sign_list = signs_of(language.signs_name)

    def join(self, records):
        types = Types(records)
        for sign in self.sign_list:
            sign.join(self, types, records)
        for sign in self.sign_list:
            settle = getattr(sign, 'settle', None)
            if settle is not None:
                settle(self, types, records)
        one_name_per_class(records)

    def read(self, node, name, source, space, members, parents):
        """One class: its signs wait for join()."""
        one = OneClass(node, name, members, self.language)
        one.parents = tuple(parents)
        for sign in self.sign_list:
            sign.read(self, one, source, space)


def type_around(node):
    """The declared type around a `new` expression: field, variable or property."""
    while node is not None and node.type not in ('variable_declaration', 'property_declaration'):
        node = node.parent
    return base(node.child_by_field_name('type')) if node is not None else ''
