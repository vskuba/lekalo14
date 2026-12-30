"""How design patterns look in the words of Java and C#.

One reader for both: the grammars name the same things a little differently, `Call` and the small questions below hide it.
The signs are the twins of signs_php.php and signs_py.py; sign_groups.py proves and joins them.
"""
import importlib
import re
from dataclasses import dataclass
from pathlib import Path

from .nodes import base, given, text
from ..sign_groups import Types, join_loops, join_one_class, one_name_per_class
from ..signs.factory_method._join import join_factory_methods
from ..signs.prototype._join import join_prototypes
from ..signs.state._join import join_states

CALLS = {'method_invocation', 'invocation_expression'}
CREATES = {'object_creation_expression', 'implicit_object_creation_expression'}
LOOPS = {'enhanced_for_statement', 'foreach_statement'}
INSIDE = {'block', 'try_statement', 'try_with_resources_statement', 'using_statement', 'lock_statement', 'synchronized_statement', 'constructor_body'}
PLAIN = {'null_literal', 'true', 'false', 'boolean_literal', 'string_literal', 'decimal_integer_literal', 'integer_literal', 'field_access',
         'member_access_expression', 'default_expression'}
WALKS = {'Iterator', 'Iterable', 'ListIterator', 'IEnumerator', 'IEnumerable', 'IAsyncEnumerable', 'IAsyncEnumerator'}
FIRST = re.compile(r'findFirst|findAny|First(OrDefault)?|Single(OrDefault)?|Find')
LOG = re.compile(r'(?i)(this\.)?_?log(ger)?\.')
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


@dataclass
class Way:
    """A call inside a method: its steps, the kept field, the hidden names and the optional way."""
    steps: list
    call: Call
    held: object
    hidden: set
    optional: str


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

    def is_kept(self, node, hidden):
        """field, field[key], field.get(key)"""
        node = bare(node)
        while node is not None and node.type in ('array_access', 'element_access_expression'):
            node = bare(node.child_by_field_name('array') or node.child_by_field_name('expression'))
        if node is not None and node.type in CALLS:
            call = Call(node)
            node = call.object if KEPT.fullmatch(call.name) else None
        return self.held(node, hidden) is not None

    def refuses(self, step, hidden):
        """throw; return null; return this.kept: nothing is done, only told."""
        if step is not None and all(LOG.match(text(one)) for one in (step.named_children if step.type == 'block' else [step])):
            return True  # it only writes to the log
        step = last_of(step)
        if step is None:
            return False
        if step.type == 'throw_statement':
            return True
        if step.type != 'return_statement':
            return False
        value = bare(step.named_children[0]) if step.named_children else None
        return value is None or value.type in PLAIN or self.is_kept(value, hidden)

    def optional_way(self, held):
        """The way a field that may be missing asks for: a chain link or a decorator."""
        return 'chain_of_responsibility' if self.how.get(held) == 'set' else 'decorator'

    @staticmethod
    def way_holds(node, call):
        """Whether a node encloses the call node of this method."""
        return node is not None and node.start_byte <= call.node.start_byte and call.node.end_byte <= node.end_byte

    @staticmethod
    def passes_call(nodes, call):
        """Whether any of the nodes makes a call of the same name on another object."""
        return any(one.name == call.name and not one.on_itself for node in nodes for one in calls(node))

    def about_held(self, condition, held, hidden):
        """A condition that tests the kept field against null."""
        return condition is not None and any(one.type == 'null_literal' or text(one) == 'null' for one in walk(condition)) and any(
            self.held(one, hidden) == held for one in walk(condition))

    def way_of(self, steps, call, held, hidden):
        """Always passes the call on: decorator. Refuses or gives what it has kept: proxy. Works itself or passes on: chain."""
        way = Way(steps, call, held, hidden, self.optional_way(held))
        outer = self.outer_way(way)
        if outer is not None:
            return outer
        for i, step in enumerate(steps):
            result = self.step_way(way, i, step)
            if result is not None:
                return result
        return 'decorator'

    def outer_way(self, way):
        """A parent expression around the call: a null guard or a compute call around the kept field."""
        up = way.call.node.parent
        while up is not None and up not in way.steps:
            result = self.wrapped_way(up, way)
            if result is not None:
                return result
            up = up.parent
        return None

    def wrapped_way(self, up, way):
        """The way one enclosing expression around the call asks for: a proxy or the optional chain."""
        if up.type == 'assignment_expression' and text(up.children[1]) == '??=' or up.type == 'binary_expression' and text(up.children[1]) == '??':
            if self.is_kept(up.named_children[0], way.hidden):
                return 'proxy'
        if up.type in CALLS and Call(up).name in ('computeIfAbsent', 'GetOrAdd', 'GetOrCreate') and self.held(Call(up).object, way.hidden):
            return 'proxy'
        if up.type == 'conditional_access_expression' and self.how.get(way.held) == 'set':
            return way.optional
        return None

    def step_way(self, way, i, step):
        """The way one top-level statement takes the call: nested block, if statement or direct."""
        if self.way_holds(step, way.call) and step.type in INSIDE:
            body = step if step.type in ('block', 'constructor_body') else step.child_by_field_name('body')
            return self.way_of(body.named_children, way.call, way.held, way.hidden) if self.way_holds(body, way.call) else 'decorator'
        if step.type == 'if_statement':
            return self.if_way(way, i, step)
        if self.way_holds(step, way.call):
            return 'decorator'
        return None

    def if_way(self, way, i, step):
        """The way a call inside an if statement takes: condition, then or other branch."""
        condition = step.child_by_field_name('condition')
        then, other = step.child_by_field_name('consequence'), step.child_by_field_name('alternative')
        if self.way_holds(condition, way.call):
            return 'decorator'
        if self.way_holds(then, way.call) or self.way_holds(other, way.call):
            return self.branch_way(way, i, condition, then, other)
        return self.condition_way(way, step)

    def branch_way(self, way, i, condition, then, other):
        """The branch that holds the call: kept object, assigned field or passing on."""
        here, rest = (then, [other] if other is not None else way.steps[i + 1:]) if self.way_holds(then, way.call) else (other, [then])
        if self.about_held(condition, way.held, way.hidden):
            return way.optional
        if self.keeps_asked(way, condition, here):
            return 'proxy'
        if self.passes_call(rest, way.call):
            return 'decorator'
        tried = self.tries_itself(condition)
        alone = len(way.steps) == 1 and not rest and not tried
        if alone or rest and self.refuses(rest[-1], way.hidden):
            return 'proxy'
        return 'chain_of_responsibility'

    def keeps_asked(self, way, condition, here):
        """A branch that keeps what was asked or stored a value in the empty name."""
        asked = {text(one) for one in walk(condition) if one.type == 'identifier'}
        return any(one.type == 'assignment_expression' and self.way_holds(one, way.call)
                   and (self.is_kept(one.child_by_field_name('left'), way.hidden)
                        or text(one.child_by_field_name('left')) in asked) for one in walk(here))

    def tries_itself(self, condition):
        """A lone condition that asks its own object before passing the call on."""
        asked = bare(condition)
        return asked.type in ('unary_expression', 'prefix_unary_expression') and any(
            one.on_itself and one.name not in self.fields for one in calls(asked))

    def condition_way(self, way, step):
        """An if statement that does not hold the call itself, and what it says about the kept field."""
        condition = step.child_by_field_name('condition')
        then = step.child_by_field_name('consequence')
        if self.about_held(condition, way.held, way.hidden):
            if not any(one.type == 'assignment_expression' for one in walk(then)):
                return way.optional
            return None
        if not self.passes_call([step], way.call) and last_of(then) is not None and last_of(then).type in ('return_statement', 'throw_statement'):
            return 'proxy' if self.refuses(then, way.hidden) else 'chain_of_responsibility'
        return None


def last_of(step):
    """The last statement of a block, or the statement itself."""
    while step is not None and step.type in ('block', 'else_clause'):
        step = step.named_children[-1] if step.named_children else None
    return step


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


@dataclass
class FunctionRun:
    """One method being read: its class, its steps and the signs reader."""
    one: object
    function: object
    add: object
    full: object
    loop: object
    forwards: dict

    def __post_init__(self):
        """Read the method's name, parameters, steps and hidden names."""
        self.own = text(self.function.child_by_field_name('name'))
        self.params = given(self.function.child_by_field_name('parameters'))
        self.steps = steps_of(self.function)
        self.hidden = {name for name, _ in self.params} | {text(c.child_by_field_name('name')) for c in walk(self.function) if c.type == 'variable_declarator'}
        self.kinds = dict(self.params)


class ClassSigns:
    """Collects the signs of all classes, then joins them."""

    def __init__(self, language):
        self.language = language
        self.sign_list = []
        folder = Path(__file__).resolve().parent.parent / 'signs' / 'classes'
        for path in sorted(folder.glob('*.py')):
            if path.stem.startswith('_') or path.stem.endswith('_test'):
                continue
            module = importlib.import_module(f'..signs.classes.{path.stem}', __package__)
            self.sign_list.append(module.SIGN())
        self.found, self.loops, self.methods = [], [], {}
        self.fields = {}  # class -> field -> (base class, item class, is a collection)
        self.state_calls = []  # (context, family, field, file, line)
        self.state_writes = []  # (writer, target or None, field, assigned class, file, line, writing method)
        self.setters = {}  # context -> method -> field
        self.setter_calls = []  # (writer, target or None, method, assigned class, file, line, calling method)
        self.callers = {}  # class -> method -> {methods that call it on itself}
        self.ctors = {}  # class -> {constructor names}
        self.copies = []  # (class, method, file, line)
        self.kept_calls = []  # (method, receiver type, file, line)

    def join(self, records):
        types = Types(records)
        join_one_class(self.found, types)
        join_factory_methods(self.methods, types)
        join_loops(self.loops, types)
        join_states(self.state_calls, self.state_writes, self.setters, self.setter_calls, types, self.callers, self.ctors)
        join_prototypes(self.copies, self.kept_calls, [], types)
        for sign in self.sign_list:
            sign.join(self, types, records)
        one_name_per_class(records)

    def read(self, node, name, source, space, members, parents):
        """One class: its signs wait for join()."""
        one = OneClass(node, name, members, self.language)
        seen = set()

        def add(kind, place, of_type=None, same=()):
            if kind not in seen:
                seen.add(kind)
                self.found.append((kind, name, of_type, source.rel, place.start_point.row + 1, set(same)))

        def full(word):
            return self.language.find(word, source, space) if word else None

        fields = {}
        for field, kind in one.fields.items():
            item = one.lists.get(field) or one.maps.get(field) or ''
            fields[field] = (full(kind), full(item), field in one.lists or field in one.maps)
        self.fields[name] = fields
        for sign in self.sign_list:
            sign.read(self, one, source, space)
        if self.language.types_of.get(node.type) == 'interface':
            return

        def loop(kind, of_type, place):
            if full(of_type):
                self.loops.append((kind, full(of_type), source.rel, place.start_point.row + 1, name))

        if any(word.split('.')[-1] in WALKS for word in parents):
            add('iterator', node)
        self.singleton(one, add)
        self.factory(one)
        self.ctors[one.name] = {one.short}
        for function in one.functions:
            for call in calls(function):
                if call.on_itself:
                    self.callers.setdefault(one.name, {}).setdefault(call.name, set()).add(
                        text(function.child_by_field_name('name')))
        forwards = {}
        for function in one.functions:
            if function not in one.creates:
                self.function(one, function, add, full, loop, forwards)
                if not any(part in source.rel for part in ('/jmh/', '/benchmark/', '/benchmarks/')):
                    self.state_prototype(one, function, full, source)
        for of_type, rows in forwards.items():
            if len({held for _, _, _, held in rows}) > 1:
                continue  # a node with two sides, not a wrapper
            ways = {way for way, _, _, _ in rows}
            kind = next(one for one in ('decorator', 'proxy', 'chain_of_responsibility') if one in ways)
            add(kind, rows[0][1].node, of_type, [own for _, _, own, _ in rows])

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
            return full(self.type_around(node))
        held = one.held(node, hidden)
        if held and held in one.fields:
            return full(one.fields[held])
        if node.type == 'identifier' and text(node) in kinds:
            return full(kinds[text(node)])
        if node.type == 'identifier' and declared and text(node) in declared:
            return full(declared[text(node)])
        return self.type_of_field(node, one, kinds, hidden, full)

    def kept_receiver(self, node, one, hidden, full):
        node = bare(node)
        if node is None:
            return None
        if node.type in ('element_access_expression', 'array_access'):
            base_node = node.child_by_field_name('expression') or node.child_by_field_name('array')
            held = one.held(base_node, hidden)
            if held:
                if held in one.lists:
                    return full(one.lists[held])
                if held in one.maps:
                    return full(one.maps[held])
                if held in one.fields:
                    return full(one.fields[held])
            return None
        if node.type in CALLS:
            call = Call(node)
            if KEPT.fullmatch(call.name) or call.name in ('Get', 'GetValueOrDefault', 'TryGetValue', 'First', 'Single'):
                held = one.held(call.object, hidden)
                if held:
                    if held in one.lists:
                        return full(one.lists[held])
                    if held in one.maps:
                        return full(one.maps[held])
            return None
        held = one.held(node, hidden)
        if held and held not in one.lists and held not in one.maps and held in one.fields:
            return full(one.fields[held])
        return None

    @staticmethod
    def uncast(node):
        node = bare(node)
        while node is not None and node.type in ('cast_expression', 'parenthesized_expression'):
            inner = node.child_by_field_name('value') or node.child_by_field_name('expression')
            if inner is None and node.named_children:
                inner = node.named_children[-1]
            node = bare(inner)
        return node

    def state_prototype(self, one, function, full, source):
        """State transitions and prototype copies: the rows join() proves."""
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
                kept = self.kept_receiver(call.object, one, hidden, full)
                if kept:
                    self.kept_calls.append((call.name, kept, rel, call.node.start_point.row + 1))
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
        self.copy_method(one, function, full, rel)

    def copy_method(self, one, function, full, rel):
        """A method returning a copy of itself, unless it builds a new value by changing the copy."""
        own = text(function.child_by_field_name('name'))
        if own.lower() in ('snapshot', 'save', 'memento'):
            return  # a copy handed out for later restoring is a memento, not a prototype
        parameters = function.child_by_field_name('parameters')
        if parameters is not None and parameters.named_children:
            return

        def is_copy(node):
            node = bare(node)
            if node is None:
                return False
            for sub in walk(node):
                if sub.type in CREATES:
                    created = base(sub.child_by_field_name('type'))
                    if created and (created.split('.')[-1] == one.short or full(created) == one.name):
                        rows = sub.child_by_field_name('arguments')
                        if rows is None:
                            rows = next((c for c in sub.named_children if c.type in ('argument_list', 'arguments')), None)
                        if rows is not None and any(re.fullmatch(r'\s*this\s*', text(arg)) for arg in rows.named_children):
                            return True
                if sub.type in CALLS:
                    call = Call(sub)
                    if call.name == 'MemberwiseClone' or call.name == 'clone' and call.by == 'super':
                        return True
            return False

        copied, mutated = set(), set()
        for step in steps_of(function):
            for node in walk(step):
                if node.type == 'variable_declarator':
                    name = text(node.child_by_field_name('name'))
                    if name:
                        if is_copy(value_of(node)):
                            copied.add(name)
                        else:
                            copied.discard(name)
                elif node.type == 'assignment_expression':
                    left, right = node.child_by_field_name('left'), node.child_by_field_name('right')
                    if left is not None and left.type == 'identifier':
                        name = text(left)
                        if is_copy(right):
                            copied.add(name)
                        else:
                            copied.discard(name)
                    else:
                        root = root_name(left)
                        if root in copied:
                            mutated.add(root)
        for step in steps_of(function):
            for node in walk(step):
                if node.type != 'return_statement':
                    continue
                value = node.named_children[0] if node.named_children else None
                if is_copy(value):
                    self.copies.append((one.name, own, rel, function.start_point.row + 1))
                    return
                inner = self.uncast(value)
                if inner is not None and inner.type == 'identifier' and text(inner) in copied and text(inner) not in mutated:
                    self.copies.append((one.name, own, rel, function.start_point.row + 1))
                    return

    def function(self, one, function, add, full, loop, forwards):
        """Every sign a method's calls and loops show, in the order they appear."""
        state = FunctionRun(one, function, add, full, loop, forwards)
        for call in [found for step in state.steps for found in calls(step)]:
            self.call_signs(state, call)
        for place in [found for step in state.steps for found in walk(step) if found.type in LOOPS]:
            self.loop_signs(state, place)

    def call_signs(self, state, call):
        """The signs one call shows: its kept field, parameter types, map and list containers."""
        self.field_call(state, call)
        self.parameter_call(state, call)
        self.map_strategy(state, call)
        self.list_strategy(state, call)

    def field_call(self, state, call):
        """A call on a kept field: a chain link, a forward to the same method, or a proxy."""
        held = state.one.held(call.object, state.hidden)
        of_type = state.full(state.one.fields.get(held))
        if not self.is_live_field(state, held, of_type):
            return
        how = state.one.how.get(held)
        if of_type == state.one.name:
            if self.chain_calls_forward(state, call, held, how):
                state.add('chain_of_responsibility', call.node, state.one.name, [call.name])
        elif call.name == state.own and how:
            state.forwards.setdefault(of_type, []).append(('proxy' if how == 'late' else state.one.way_of(state.steps, call, held, state.hidden), call, state.own, held))

    @staticmethod
    def is_live_field(state, held, of_type):
        """A kept non-static field of the class that has a resolved type."""
        return bool(held and of_type and held not in state.one.static)

    def chain_calls_forward(self, state, call, held, how):
        """A field of the class itself gives the call to its next link and does not pass it on as a decorator."""
        return how in ('given', 'set') and state.one.way_of(state.steps, call, held, state.hidden) != 'decorator' or how == 'set' and self.asks_next(state.function, held, state.one, state.hidden)

    def parameter_call(self, state, call):
        """A call through a parameter type: a chain link or a visitor; a bare next call as a chain link."""
        called = text(call.object) if call.object is not None and call.object.type == 'identifier' else None
        if called in state.kinds:
            self.parameter_kind_signs(state, call, called)
        if call.object is None and not call.by and call.name in state.kinds and call.name.lower().startswith('next') and len(state.params) > 1:
            state.add('chain_of_responsibility', call.node, same=[state.own])

    def parameter_kind_signs(self, state, call, called):
        """The chain and visitor signs when the called name is a parameter."""
        to_next = called.lower().startswith('next') and call.name == state.own and len(state.params) > 1
        if to_next or re.search(r'Chain$', state.kinds[called]) and call.args:
            state.add('chain_of_responsibility', call.node, same=[state.own])
        by_type = re.fullmatch(r'(?i)visit', call.name) and 'Visitor' in state.kinds[called]
        if len(call.args) == 1 and text(call.args[0]) == 'this' and (by_type or re.match(r'[vV]isit[A-Z]', call.name)):
            state.add('visitor', call.node, same=[state.own])

    def map_strategy(self, state, call):
        """A strategy chosen from a map of types by a key that is not a literal."""
        inner = bare(call.object)
        if inner is not None and inner.type in CALLS and Call(inner).name in ('get', 'getOrDefault') and Call(inner).args:
            table, key = state.one.held(Call(inner).object, state.hidden), Call(inner).args[0]
        elif inner is not None and inner.type == 'element_access_expression':
            table, key = state.one.held(inner.child_by_field_name('expression'), state.hidden), inner
        else:
            table = key = None
        if table in state.one.maps and 'literal' not in key.type:
            state.loop('strategy', state.one.maps[table], call.node)

    def list_strategy(self, state, call):
        """A strategy picked by findFirst or a composite walking every item of a list."""
        picked = state.one.root(call.object, state.hidden) if FIRST.fullmatch(call.name) else None
        if picked in state.one.lists and any(asked for asked in self.lambdas(call.node)):
            state.loop('strategy', state.one.lists[picked], call.node)
        each = state.one.root(call.object, state.hidden)
        if each in state.one.lists and any(asked.name == state.own for asked in self.lambdas(call.node)):
            state.add('composite', call.node, state.full(state.one.lists[each]), [])

    def loop_signs(self, state, place):
        """A loop over a kept list: a composite that calls the same method, or a loop pattern."""
        at = place.child_by_field_name
        java = place.type == 'enhanced_for_statement'
        source, part = state.one.held(at('value') if java else at('right'), state.hidden), text(at('name') if java else at('left'))
        if source not in state.one.lists:
            return
        body = at('body')
        if any(c.name == state.own and text(c.object) == part for c in calls(body)):
            state.add('composite', place, state.full(state.one.lists[source]), [])
        kind = self.kind_of_loop(body, part)
        if kind:
            state.loop(kind, state.one.lists[source], place)

    @staticmethod
    def asks_next(function, held, one, hidden):
        """if (next == null) return …; return next.check(…)"""
        return any(c.type in ('binary_expression', 'is_pattern_expression') and 'null' in text(c) and any(one.held(x, hidden) == held for x in walk(c))
                   for c in walk(function)) or any(c.type == 'conditional_access_expression' for c in walk(function))

    @staticmethod
    def lambdas(node):
        """Calls on the part itself inside the lambdas of a call: part -> part.fits(x)."""
        for one in walk(node):
            if one.type == 'lambda_expression':
                names = {text(c) for c in walk(one.child_by_field_name('parameters')) if c.type in ('identifier', 'implicit_parameter')}
                for call in calls(one.child_by_field_name('body')):
                    if text(call.object) in names:
                        yield call
            elif one.type == 'method_reference':  # Part::print
                yield Reference(text(one.named_children[-1]))

    @staticmethod
    def kind_of_loop(body, part):
        steps = body.named_children if body.type == 'block' else [body]

        def on_part(node):
            node = bare(node)
            return node is not None and node.type in CALLS and text(Call(node).object) == part

        for i, step in enumerate(steps):
            if step.type == 'if_statement':
                condition = bare(step.child_by_field_name('condition'))
                refused = condition.type in ('unary_expression', 'prefix_unary_expression') and text(condition).startswith('!')
                then = step.child_by_field_name('consequence')
                inside = then.named_children if then.type == 'block' else [then]
                chosen = (steps[i + 1:] if inside and inside[0].type == 'continue_statement' else []) if refused else inside
                works = any(text(c.object) == part for one in chosen for c in calls(one))
                ends = any(one.type in ('return_statement', 'break_statement') for one in chosen)
                if on_part(condition.named_children[-1] if refused else condition) and works and ends:
                    return 'strategy'
            if step.type == 'expression_statement' and step.named_children[0].type == 'assignment_expression':
                left, right = (step.named_children[0].child_by_field_name(one) for one in ('left', 'right'))
                if left.type == 'identifier' and on_part(right) and any(text(one) == text(left) for one in Call(bare(right)).args):
                    return 'pipes_and_filters'
        return None

    def singleton(self, one, add):
        """All constructors are private, one object of the class is made, a static field keeps it."""
        if not one.creates or not all('private' in marks(c) or self.language.ending == '.cs' and not marks(c) for c in one.creates):
            return
        body = one.node.child_by_field_name('body')
        made = [c for c in walk(body) if c.type == 'object_creation_expression' and base(c.child_by_field_name('type')) == one.short
                or c.type == 'implicit_object_creation_expression' and self.type_around(c) == one.short]
        if len(made) != 1:
            return
        up = made[0].parent
        while up is not None and up != body:
            if up.type in ('field_declaration', 'property_declaration') and 'static' in marks(up):
                return add('singleton', made[0])
            if up.type == 'assignment_expression' and one.held(up.child_by_field_name('left')) in one.static:
                return add('singleton', made[0])
            if up.type == 'assignment_expression' and any(  # result = new Only(); instance = result
                    c.type == 'assignment_expression' and one.held(c.child_by_field_name('left')) in one.static
                    and text(c.child_by_field_name('right')) == text(up.child_by_field_name('left')) for c in walk(body)):
                return add('singleton', made[0])
            up = up.parent

    @staticmethod
    def type_around(node):
        while node is not None and node.type not in ('variable_declaration', 'property_declaration'):
            node = node.parent
        return base(node.child_by_field_name('type')) if node is not None else ''

    def factory(self, one):
        """Which methods a class calls on itself, and which only create an object."""
        own = self.methods.setdefault(one.name, {})
        for function in one.functions:
            if function in one.creates:
                continue
            steps = steps_of(function)
            facts = own.setdefault(text(function.child_by_field_name('name')), {})
            facts['creates'] = facts.get('creates', True) and self.only_creates(steps)
            for step in steps:
                for call in calls(step):
                    if call.on_itself:
                        own.setdefault(call.name, {}).setdefault('called', call.node.start_point.row + 1)

    @staticmethod
    def only_creates(steps):
        made, gives = {}, []
        for step in steps:
            for one in walk(step):
                if one.type == 'variable_declarator':
                    value = value_of(one)
                    made[text(one.child_by_field_name('name'))] = value is not None and value.type in CREATES
                elif one.type == 'assignment_expression' and one.child_by_field_name('left').type == 'identifier':
                    made[text(one.child_by_field_name('left'))] = False
                elif one.type == 'return_statement':
                    gives.append(bare(one.named_children[0]) if one.named_children else None)
        if len(steps) == 1 and steps[0].type in CREATES:  # => new Product()
            return True
        return bool(gives) and all(one is not None and (one.type in CREATES or made.get(text(one), False)) for one in gives)

