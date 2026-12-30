"""Adapter: a type answers for a trait of this project by handing the work to one object of a library.

The class keeps exactly one foreign object: its type is named in the imports and is not a type of this project,
not plain data, not a stream, not a collection, not a date, a logger, an error, an identifier, and not a generic name.
At least half of the contract methods it writes pass their parameters to that object and give its answer back;
a method that works on the answer further, or makes an answer of its own, hands nothing over.
"""
from ...trees.rust_signs import (BOXES, CONTAINERS, EVERYDAY, MAPS, PLAIN, add, field_root, given_back,
                                given_names, kept, method_of, text, unwrapped, walk)

STREAMS = {'File', 'Stdin', 'Stdout', 'Stderr', 'BufReader', 'BufWriter', 'Cursor', 'TcpStream', 'TcpListener',
           'UdpSocket', 'UnixStream', 'UnixListener', 'Read', 'Write', 'Formatter', 'StdFile', 'LineWriter',
           'ChildStdout', 'ChildStderr', 'ChildStdin', 'GzDecoder', 'GzEncoder', 'Decoder', 'Encoder'}
DATES = {'Instant', 'SystemTime', 'Duration', 'NaiveDate', 'NaiveDateTime', 'DateTime', 'Utc', 'Local', 'Elapsed'}
LOGS = {'Logger', 'Subscriber', 'TraceSubscriber'}
FAULTS = {'Error', 'IoError', 'Anyhow', 'Result'}
IDS = {'Uuid', 'Ulid', 'SocketAddr', 'Metadata', 'Span', 'TokenStream', 'Literal', 'HeaderMap'}
SKIP = STREAMS | DATES | LOGS | FAULTS | IDS | CONTAINERS | MAPS | PLAIN | BOXES


def library_type(signs, word, space, params):
    """A type the file took from a library: named by an import whose root is none of the crates of this project."""
    if not word or word.split('.')[-1] in SKIP or word.split('.')[0] in params:
        return False  # `T::Item` of a type parameter is no object of a library
    parts = word.split('.')
    crates = signs.language.crates
    items = signs.language.items[space]
    places = signs.language.items
    hit = items.get(parts[0])
    if hit is None and len(parts) == 1 and space + '.' + parts[0] in signs.language.items:
        return False  # a module of this project: the name comes from inside
    if hit is not None:
        if hit[0] != 'use':
            return False  # the type, or a module of this project
        root = hit[1][0] if hit[1] else ''
        return outside(root, crates, space, places)
    if len(parts) > 1:
        return outside(parts[0], crates, space, places)
    given = items.get('*', ('all', []))[1]
    roots = [one[0] for one in given if one]
    return bool(roots) and all(outside(one, crates, space, places) for one in roots)


def empty():
    class _None:
        type, start_byte = '', -1
    return _None()


def outside(root, crates, space, places):
    """Whether the first name of a path stands for something outside this project."""
    return bool(root) and root not in ('crate', 'self', 'super') and root.replace('-', '_') not in crates \
        and space + '.' + root not in places


class AdapterSign:
    def __init__(self):
        self.found = {}  # trait record -> [[record, file, line]]

    # ---- read: one file at a time ----

    def read(self, signs, source):
        for impl in signs.file_impls.get(source, []):
            if not impl.trait_full or impl.record not in signs.language.records:
                continue
            info = signs.traits.get(impl.trait_full)
            if info is None or impl.trait_key in EVERYDAY:
                continue  # the contract is a trait of a library, or one every type may have
            struct = signs.structs.get(impl.record)
            if struct is None:
                continue
            objects = []
            for field, (node, _) in list(struct.fields.items()) + list(struct.placed.items()):
                holds = kept(node)
                if holds is None or holds[0] != 'concrete':
                    continue  # a trait object, a function: the class keeps no single library object
                if not library_type(signs, holds[1], struct.space, struct.params | impl.params):
                    continue
                objects.append(field)
            if len(objects) != 1:
                continue  # two foreign objects: the class serves two worlds, not one adapter
            contract = self.contract(signs, impl, info)
            written = [one for one in contract if any(signs.own(two) == one for two in impl.functions)]
            hands = []
            for method in written:
                function = next(two for two in impl.functions if signs.own(two) == method)
                line = self.hands_over(signs, function, objects[0])
                if line is not None:
                    hands.append(line)
            if not hands or 2 * len(hands) < len(written):
                continue  # less than half of the written contract goes to the library object
            rows = self.found.setdefault(impl.trait_full, [])
            if not any(one[0] == impl.record for one in rows):
                rows.append([impl.record, impl.source.rel, min(hands)])

    def contract(self, signs, impl, info):
        """The methods of this project's trait that the block answers for."""
        return list(info.required) + list(info.provided)

    def hands_over(self, signs, function, field):
        """The first call that gives its parameters to the kept object and returns its answer."""
        body = signs.body(function)
        if body is None:
            return None
        names = given_names(function)
        bound = {}
        for one in walk(body):
            if one.type == 'let_declaration':
                target, value = one.child_by_field_name('pattern'), one.child_by_field_name('value')
                if target is not None and target.type == 'identifier':
                    bound[text(target)] = value
        for one in walk(body):
            if one.type != 'call_expression' or field_root(method_of(one)[1]) != field:
                continue
            if self.chained(one):
                continue  # the answer goes on into another call, not back to the caller
            args = method_of(one)[2]
            if names and not any(self.takes_param(two, names, bound) for two in args):
                continue  # the parameters of the method never reach the kept object
            if not self.answer_returned(body, one, bound):
                continue
            return one.start_point.row + 1
        return None

    def takes_param(self, node, names, bound):
        """Whether the value IS one of the parameters: through one conversion or one local name, but not
        merely mentioned inside a closure the class runs itself — that is work over the answer, not a hand-over."""
        name = unwrapped(node)
        if name in names:
            return True
        return name in bound and self.takes_param(bound[name], names, bound)

    def chained(self, call):
        """The answer of the call is worked on further inside the same expression."""
        up = call.parent
        return up is not None and up.type == 'field_expression' \
            and self.same(up.child_by_field_name('value') or empty(), call)

    def answer_returned(self, body, call, bound):
        """The method gives the answer back, or gives nothing at all."""
        answers = given_back(body)
        if not answers:
            return True  # nothing comes back to the caller: the call is the whole work
        for value in answers:
            if any(self.same(two, call) for two in walk(value)):
                return True
            name = unwrapped(value)
            if name in bound and any(self.same(two, call) for two in walk(bound[name])):
                return True
        return False

    def same(self, one, other):
        return one.type == other.type and one.start_byte == other.start_byte

    # ---- join: all files are known ----

    def join(self, signs, records):
        for trait_full, rows in self.found.items():
            first = min(rows, key=lambda one: (one[1], one[2]))
            if first[0] not in records:
                continue
            add(records[first[0]], 'adapter', trait_full, first[1], first[2], sorted(set(one[0] for one in rows)))


SIGN = AdapterSign
