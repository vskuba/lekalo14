"""Registry: a type keeps objects or functions under a name: one method puts one in, another gives it back by that name.

The field is a map `HashMap<K, V>` whose values are objects or functions and whose keys are names: a text parameter,
or a name read from the kept thing itself. A method other than the constructor puts one of its parameters into the map
under such a name, and another method gives the kept thing back by the key it is given. None of these: numbers and
objects as keys, plain data as values, a map filled only where the type is made, a getter that writes the map itself
or asks another method to do it, because then it makes the missing entry instead of giving back what was put.
"""
from ...trees.rust_signs import (MAPS, add, field_root, given_back, given_names, given_nodes, head, kept, method_of,
                                text, type_args, unwrapped, walk)

NAMES = {'String', 'str', 'Cow', 'OsString', 'Path', 'PathBuf'}
WRITES = {'insert', 'insert_with', 'or_insert', 'or_insert_with', 'get_or_insert', 'get_or_insert_with', 'append',
          'extend'}
READS = {'get', 'get_mut', 'remove', 'contains_key', 'values', 'keys'}
MAKES = WRITES | {'entry', 'or_default'}
CONVERSIONS = {'to_string', 'to_owned', 'as_str', 'as_ref', 'into', 'clone', 'borrow', 'borrow_mut', 'deref'}



def map_held(node):
    """What a map field holds: (key node, value node) for HashMap<K, V>, BTreeMap<K, V>, None otherwise."""
    if node is None or head(node) not in MAPS:
        return None
    args = type_args(node)
    return (args[0], args[1]) if len(args) == 2 else None


def parameters(function):
    """{name: type node} of the values a function takes."""
    return dict(given_nodes(function.child_by_field_name('parameters')))


def made_here(value):
    """An object made in this method: `X::new(...)`, `X::value(...)`, a plain `X(...)` of a type."""
    inner = value.child_by_field_name('function')
    if inner is None:
        return False
    if inner.type in ('scoped_identifier', 'identifier', 'type_identifier'):
        return text(inner).split('::')[-1].islower() or head(inner) == text(inner)
    return False


def functions_of(blocks):
    """Every method the type writes, in all its impl blocks."""
    return [one for block in blocks for one in block.functions]


def name_kind(node):
    """Whether the type of a value is a name: text, or a reference to text."""
    while node is not None and node.type in ('reference_type', 'parenthesized_expression'):
        node = node.child_by_field_name('type')
    if node is None:
        return False
    word = head(node)
    if word == 'Box':
        args = type_args(node)
        return bool(args) and head(args[0]) == 'str'
    return word in NAMES


def core(node):
    """The value under one plain conversion of the language: String::from(name) -> name, name.to_string() -> name."""
    while node is not None:
        if node.type in ('reference_expression', 'parenthesized_expression'):
            node = node.child_by_field_name('value') or (node.named_children[0] if node.named_children else None)
            continue
        if node.type == 'call_expression':
            word, on, args = method_of(node)
            if word in CONVERSIONS:
                node = on if on is not None else (args[0] if args else None)
                continue
            if word == 'from' and args:
                node = args[0]
                continue
            return node
        return node
    return None


class RegistrySign:
    def __init__(self):
        self.found = {}  # record -> [file, line, [proofs of what is kept]]

    # ---- read: one file at a time ----

    def read(self, signs, source):
        for impl in signs.file_impls.get(source, []):
            if impl.record not in signs.language.records:
                continue
            struct = signs.structs.get(impl.record)
            if struct is None:
                continue
            blocks = signs.record_impls.get(impl.record, [impl])
            maps = {field: map_held(node) for field, (node, _) in struct.fields.items()}
            maps = {one: two for one, two in maps.items() if two is not None}
            if not maps:
                continue
            writers, puts = self.puts(signs, blocks, maps, struct)
            if not puts:
                continue
            calls = {signs.own(one): self.on_self(one) for one in functions_of(blocks)}
            for block in blocks:
                for function in block.functions:
                    if signs.is_ctor(function):
                        continue
                    for field, proofs in puts.items():
                        if signs.own(function) in writers.get(field, ()):
                            continue
                        line = self.gives_back(signs, function, field, writers, calls)
                        if line is None:
                            continue
                        row = self.found.setdefault(impl.record, [block.source.rel, line, []])
                        row[1] = min(row[1], line)
                        row[2] += proofs
                        break

    def puts(self, signs, blocks, maps, struct):
        """{field: [methods writing it]} and {field: [proofs]} of the puts of a parameter under a name."""
        writers, proofs = {}, {}
        for function in functions_of(blocks):
            if signs.is_ctor(function):
                continue
            names, types = given_names(function), parameters(function)
            for one in walk(function):
                if one.type != 'call_expression':
                    continue
                word, receiver, args = method_of(one)
                field = field_root(receiver)
                if field not in maps:
                    continue
                if word in WRITES:
                    writers.setdefault(field, set()).add(signs.own(function))
                if word not in ('insert', 'insert_with') or len(args) < 2:
                    continue
                key, value = args[0], args[1]
                proof = self.proof(signs, maps[field][1], value, names, types, struct)
                if proof is not None and self.key_is_name(key, value, names, types):
                    proofs.setdefault(field, []).append(proof)
        return writers, proofs

    def named(self, signs, holds, struct):
        """The full name of a kept type, as this file reads it."""
        if holds is None or not holds[1]:
            return holds
        full = signs.resolve(holds[1], struct.source, struct.space)
        return holds[0], full or holds[1].split('.')[-1]

    def key_is_name(self, key, value, names, types):
        """The key is a name: a text parameter of the method, or a thing read from the kept object itself."""
        node = core(key)
        if node is None:
            return False
        if node.type == 'identifier' and text(node) in names:
            return name_kind(types.get(text(node)))
        if node.type == 'call_expression':
            return self.reads_value(method_of(node)[1], value, names)
        if node.type == 'field_expression':
            return self.reads_value(node.child_by_field_name('value'), value, names)
        return False

    def reads_value(self, node, value, names):
        """Whether an expression reaches the kept thing itself: `handler.name()` reads the handler it is put with."""
        if node is None:
            return False
        if node.type == 'identifier':
            return text(node) in names and text(node) == unwrapped(value)
        if node.type == 'self':
            return False
        return any(self.reads_value(two, value, names) for two in node.named_children)

    def proof(self, signs, node, value, names, types, struct):
        """What the map keeps: the type of the parameter put in, or the type made in this method."""
        declared = self.named(signs, kept(node), struct)
        name = unwrapped(value)
        if name in names and types.get(name) is not None:
            return self.named(signs, kept(types[name]), struct) or declared
        if value.type == 'struct_expression':
            return 'concrete', text(value.child_by_field_name('name'))
        if value.type == 'call_expression':
            inner = value.child_by_field_name('function')
            word = text(inner).split('::')[0] if inner is not None and inner.type == 'scoped_identifier' else ''
            if word and word not in ('Box', 'Arc', 'Rc') and made_here(value):
                return self.named(signs, ('concrete', word), struct)
        return None

    def gives_back(self, signs, function, field, writers, calls):
        """The line where the method gives back what the map keeps under the key it is given."""
        body = signs.body(function)
        if body is None:
            return None
        names = given_names(function)
        for value in given_back(body):
            if field_root(value) != field:
                continue
            words = {method_of(t)[0] for t in walk(value) if t.type == 'call_expression'}
            if not words & READS:
                continue
            if not any(method_of(t)[0] in READS and field_root(method_of(t)[1]) == field
                       and any(unwrapped(two) in names for two in self.args(t))
                       for t in walk(value) if t.type == 'call_expression'):
                continue  # the key is not the parameter of this method
            if self.reaches_writer(signs.own(function), writers, calls, field):
                continue
            return value.start_point.row + 1
        return None

    def args(self, call):
        return call.child_by_field_name('arguments').named_children if call.child_by_field_name('arguments') else []

    def on_self(self, function):
        """The names of the methods this one calls on itself."""
        out = set()
        for one in walk(function):
            if one.type != 'call_expression':
                continue
            receiver = method_of(one)[1]
            if receiver is not None and receiver.type == 'self':
                out.add(method_of(one)[0])
        return out

    def reaches_writer(self, own, writers, calls, field):
        """Whether the getter asks, directly or through its own methods, one that writes the map."""
        keep = writers.get(field, set())
        seen, queue = {own}, [own]
        while queue:
            for name in calls.get(queue.pop(), set()):
                if name in seen:
                    continue
                if name in keep:
                    return True
                seen.add(name)
                queue.append(name)
        return False

    # ---- join: all files are known ----

    def join(self, signs, records):
        for record, (rel, line, proofs) in self.found.items():
            if record not in records or not self.real_proof(signs, records, proofs):
                continue
            add(records[record], 'registry', record, rel, line, [record])

    def real_proof(self, signs, records, proofs):
        """The kept thing is a trait, a function, a class with work of its own, or a type of a library."""
        for kind, word in proofs:
            if kind in ('dyn', 'fn'):
                return True
            if word not in records:
                return True  # a type of a library: it works for itself
            if records[word]['kind'] == 'interface' or signs.works(word):
                return True
        return False


SIGN = RegistrySign
