"""Observer: a type keeps a list of objects or functions given to it and tells every one of them.

A field of the shape `Vec<T>`, `VecDeque<T>` or `HashMap<K, Vec<T>>` whose item is an object or a function keeps them.
One method other than the constructor puts one of its own parameters into the list; another method goes over the list
and calls every kept one as a line of its own, so that nobody answers the caller and nothing stops the walk.
None of these: a loop that gathers answers or stops at the first one, a queue taken apart to be worked through,
a list the class fills from itself, a group calling its own parts through the same method (that is a composite).
"""
from ...trees.rust_signs import (MAPS, add, field_root, given_names, head, kept, method_of, text, type_args,
                                unwrapped, walk)

ADDS = {'push', 'push_back', 'push_front', 'insert', 'insert_with', 'extend_one'}
TAKES = {'pop', 'pop_front', 'pop_back', 'drain', 'take', 'split_off'}
LISTS = {'iter', 'iter_mut', 'values', 'values_mut', 'clone', 'into_iter', 'get', 'get_mut', 'get_or_insert',
         'get_or_insert_with', 'entry', 'or_default', 'or_insert', 'or_insert_with', 'first', 'last'}
SINGLES = {'get', 'get_mut', 'first', 'first_mut', 'last', 'last_mut', 'remove', 'pop', 'swap_remove'}
LISTS_OF_MAP = {'values', 'values_mut', 'get', 'get_mut', 'remove', 'entry', 'or_default', 'or_insert',
                'or_insert_with', 'get_or_insert', 'get_or_insert_with'}
STEPS = {'for_each', 'try_for_each', 'map', 'filter', 'filter_map', 'flat_map', 'any', 'all', 'find', 'position',
         'retain', 'fold', 'collect', 'for_each'}


def binds(node):
    """Every name a pattern of the grammar gives: `x`, `&x`, `mut x`, `(a, b)`."""
    return {text(one) for one in walk(node) if one.type == 'identifier'}


def closure_names(closure):
    """The names a closure is called with, through the patterns of the language."""
    params = closure.child_by_field_name('parameters')
    return binds(params) if params is not None else set()


def dropped(node):
    """A call made as a line of its own: what it gives back goes nowhere."""
    return node is not None and node.parent is not None and node.parent.type == 'expression_statement'


def list_kept(node):
    """The object or function a list field keeps: None when the field is no list of objects."""
    if node is None:
        return None
    word = head(node)
    if word in ('Vec', 'VecDeque', 'BinaryHeap', 'LinkedList'):
        args = type_args(node)
        return kept(args[0]) if args else None
    if word in MAPS:
        args = type_args(node)  # a map of lists: the key names the event, the value keeps the objects
        if len(args) != 2 or head(args[1]) not in ('Vec', 'VecDeque', 'BinaryHeap', 'LinkedList'):
            return None
        rows = type_args(args[1])
        return kept(rows[0]) if rows else None
    return None


VOID = {'unwrap', 'expect', 'as_ref', 'as_mut', 'deref', 'borrow', 'borrow_mut', 'cloned', 'copied', 'to_owned'}


def tail(value):
    """The first call of a chain that says what the chain gives: self.map.get(&k).unwrap() -> get."""
    node = value
    while node is not None:
        if node.type in ('reference_expression', 'parenthesized_expression'):
            node = node.child_by_field_name('value') or (node.named_children[0] if node.named_children else None)
            continue
        if node.type != 'call_expression':
            return ''
        word = method_of(node)[0]
        if word and word not in VOID:
            return word
        node = method_of(node)[1]
    return ''


def closure_of(call):
    """The closure a call is given as its last value."""
    args = call.child_by_field_name('arguments').named_children if call.child_by_field_name('arguments') else []
    return args[-1] if args and args[-1].type == 'closure_expression' else None


class ObserverSign:
    def __init__(self):
        self.found = {}  # record -> [file, line, [full names of the kept types]]

    # ---- read: one file at a time ----

    def read(self, signs, source):
        for impl in signs.file_impls.get(source, []):
            if impl.record not in signs.language.records:
                continue
            struct = signs.structs.get(impl.record)
            if struct is None:
                continue
            for field, (node, _) in struct.fields.items():
                item = list_kept(node)
                if item is None or not self.filled(signs, impl, field) or self.emptied(impl, field):
                    continue
                is_map = head(node) in MAPS
                noticed = [(function, one, names) for function in impl.functions
                           for one, names in self.walks(function, field, is_map)[0]
                           if self.quiet(signs, impl, function, one, names)]
                if not noticed or self.reads(impl, field, is_map, noticed):
                    continue  # nobody tells them, or they are read for their data
                line = min(one.start_point.row + 1 for _, one, _ in noticed)
                row = self.found.setdefault(impl.record, [impl.source.rel, line, []])
                row[1] = min(row[1], line)
                if item[1]:
                    full = signs.resolve(item[1], impl.source, impl.space)
                    row[2].append(full if full and full in signs.language.kinds else item[1].split('.')[-1])

    def filled(self, signs, impl, field):
        """Whether a method other than the constructor puts one of its own parameters into the list."""
        for function in impl.functions:
            if signs.is_ctor(function):
                continue
            names = given_names(function)
            for one in walk(function):
                if one.type != 'call_expression':
                    continue
                word, receiver, args = method_of(one)
                if word not in ADDS or field_root(receiver) != field or not args:
                    continue
                value = args[-1] if word.startswith('insert') and len(args) > 1 else args[0]
                if unwrapped(value) in names:
                    return True
        return False

    def emptied(self, impl, field):
        """Whether the list is taken apart: an item pulled out of it and worked on."""
        for function in impl.functions:
            for one in walk(function):
                if one.type == 'call_expression' and method_of(one)[0] in TAKES \
                        and field_root(method_of(one)[1]) == field:
                    return True
        return False

    # ---- what one method walks ----

    def chain_names(self, value):
        """The names of the calls a chain makes, from the outer one inward."""
        out, node = [], value
        while node is not None:
            if node.type in ('reference_expression', 'parenthesized_expression'):
                node = node.child_by_field_name('value') or (node.named_children[0] if node.named_children else None)
                continue
            if node.type != 'call_expression':
                if node.type == 'index_expression':
                    out.append('get')
                return out
            out.append(method_of(node)[0])
            node = method_of(node)[1]
        return out

    def holds(self, value, field, is_map, kinds):
        """What a value keeps: 'item', 'list', 'map' of lists, or None when it is not of the kept ones."""
        if value is None:
            return None
        if value.type == 'identifier':
            return kinds.get(text(value))
        if field_root(value) != field:
            return None
        names = {one for one in self.chain_names(value) if one}
        if is_map:
            return None if 'keys' in names else ('list' if names & (LISTS_OF_MAP) else 'map')
        return 'item' if names & SINGLES else 'list'

    def walks(self, function, field, is_map):
        """([(node, the kept ones it calls)], the names holding one kept object) of the loops inside a method."""
        lets, fors, steps = [], [], []
        for one in walk(function):
            if one.type == 'let_declaration':
                target, value = one.child_by_field_name('pattern'), one.child_by_field_name('value')
                if target is not None and target.type == 'identifier' and value is not None:
                    lets.append((text(target), value))
            elif one.type == 'for_expression':
                pattern, value = one.child_by_field_name('pattern'), one.child_by_field_name('value')
                if pattern is not None:
                    binders = [x for x in pattern.named_children if x.type == 'identifier'] or [pattern]
                    fors.append((one, [text(t) for t in binders], value))
            elif one.type == 'call_expression' and method_of(one)[0] in STEPS:
                closure = closure_of(one)
                steps.append((one, closure_names(closure) if closure is not None else set()))
        kinds = {}
        for _ in range(3):
            for name, value in lets:
                kind = self.holds(value, field, is_map, kinds)
                if kind in ('item', 'list', 'map'):
                    kinds[name] = kind
            for _node, binders, value in fors:
                kind = self.holds(value, field, is_map, kinds)
                if kind == 'list':
                    kinds.update({one: 'item' for one in binders})
                elif kind == 'map' and binders:
                    kinds[binders[-1]] = 'list'
            for node, names in steps:
                if names and self.rooted(node, field, kinds, is_map):
                    kinds.update({one: 'item' for one in names})
        found = [(node, {binders[-1]}) for node, binders, value in fors
                 if self.holds(value, field, is_map, kinds) == 'list' and binders]
        found += [(node, names) for node, names in steps
                  if names and method_of(node)[0] in ('for_each', 'try_for_each') and self.rooted(node, field, kinds, is_map)]
        return found, {one for one, kind in kinds.items() if kind == 'item'}

    def rooted(self, node, field, kinds, is_map):
        """Whether a chain of calls walks the kept list itself, or a name that holds it."""
        current = node
        while current is not None and current.type == 'call_expression':
            receiver = method_of(current)[1]
            if receiver is None:
                return False
            if field_root(receiver) == field and self.holds(receiver, field, is_map, kinds) == 'list' \
                    or (receiver.type == 'identifier' and kinds.get(text(receiver)) == 'list'):
                return True
            current = receiver
        return False

    def quiet(self, signs, impl, function, node, names):
        """Every kept one is called as a line of its own, and nothing answers the walk or stops it."""
        inside = node.child_by_field_name('body') or node
        if any(t.type in ('break_expression', 'continue_expression', 'return_expression', 'try_expression')
               for t in walk(inside)):
            return False
        calls = [t for t in walk(inside) if t.type == 'call_expression' and self.on_kept(t, names)]
        if not calls or any(not dropped(t) for t in calls):
            return False
        if self.built_for_loop(signs, impl, function, node, calls):
            return False  # an object made here, handed to the kept ones and worked on after: a build, not a notice
        own = signs.own(function)
        return not (signs.self_kind(function) is not None and all(method_of(t)[0] == own for t in calls))

    def built_for_loop(self, signs, impl, function, node, calls):
        """Whether the walk feeds an object made in the method before it and used after it."""
        made = set()
        for one in walk(function):
            if one.type != 'let_declaration' or one.start_point.row >= node.start_point.row:
                continue
            target, value = one.child_by_field_name('pattern'), one.child_by_field_name('value')
            if target is None or target.type != 'identifier' or value is None:
                continue
            if signs.maker(value, impl.source, impl.space):
                made.add(text(target))  # a construction, a box, or a call declared to give a type back
        if not made:
            return False
        fed = {one for call in calls for two in method_of(call)[2]
               for one in (unwrapped(two), self.root_name(two)) if one in made}
        if not fed:
            return False
        return any(one.type == 'identifier' and text(one) in fed and one.start_point.row > node.end_point.row
                   for one in walk(function))

    def reads(self, impl, field, is_map, noticed):
        """Whether a method asks the kept objects for their data instead of calling them."""
        for function in impl.functions:
            _walks, items = self.walks(function, field, is_map)
            if not items:
                continue
            spots = {node.id for one, node, _ in noticed if one is function}
            for one in walk(function):
                if self.within(one, spots):
                    continue  # inside the walk that only calls them
                if one.type == 'call_expression':
                    _word, receiver, args = method_of(one)
                    if receiver is not None and text(receiver) in items and not dropped(one):
                        return True  # the answer of a kept one is used
                    if any(unwrapped(two) in items for two in args):
                        return True  # a kept one handed to somebody else
                elif one.type == 'field_expression' and one.child_by_field_name('value') is not None \
                        and text(one.child_by_field_name('value')) in items:
                    return True  # listener.id: the data of a kept one
                elif one.type == 'return_expression' and any(text(t) in items for t in walk(one) if t.type == 'identifier'):
                    return True  # a kept one given out of the class
        return False

    def root_name(self, node):
        """The local a value starts from, one step of the language aside: report.value -> report."""
        while node is not None and node.type in ('field_expression', 'reference_expression', 'parenthesized_expression'):
            inner = node.child_by_field_name('value') or (node.named_children[0] if node.named_children else None)
            if inner is not None and inner.type == 'identifier':
                return text(inner)
            node = inner
        return None

    def within(self, node, spots):
        """Whether a node stands inside one of the walks that only call the kept ones."""
        one = node
        while one is not None:
            if one.id in spots:
                return True
            one = one.parent
        return False

    def on_kept(self, call, names):
        """The call goes on a kept one: `one.notify(x)`, or `one(x)` for a kept function."""
        inner = call.child_by_field_name('function')
        if inner is None:
            return False
        if inner.type == 'identifier':
            return text(inner) in names
        if inner.type == 'field_expression':
            return text(inner.child_by_field_name('value')) in names
        return False

    # ---- join: all files are known ----

    def join(self, signs, records):
        for record, (rel, line, types) in self.found.items():
            if record not in records:
                continue
            parts = {record}
            for full in types:
                parts |= signs.below(full)
            add(records[record], 'observer', record, rel, line, parts)


SIGN = ObserverSign
