"""Data Transfer Object for Java and C#: classes that only carry data over a border and hold no work.

The proof is the use or mark of a framework: a type of a request body (@RequestBody, [FromBody]),
what a handler gives back, or a serialiser's mark on its fields. The name proves nothing, and a
class with work of its own is no carrier.
"""
import re

from ...sign_groups import add
from ...trees.class_signs import function_name, generic_arguments
from ...trees.nodes import base
from ._marks import in_roots, resolve_word, resolved_marks

BODY_MARKS = {
    'RequestBody': (('org.springframework.web.bind.annotation', 'io.micronaut.http.annotation', 'jakarta.ws.rs'), 'RequestBody'),
    'FromBody': (('Microsoft.AspNetCore.Mvc',), 'FromBody'),
}
ROUTE_MARKS = {'GetMapping', 'PostMapping', 'PutMapping', 'DeleteMapping', 'PatchMapping', 'RequestMapping', 'Path',
               'Get', 'Post', 'Put', 'Delete', 'Patch', 'HttpGet', 'HttpPost', 'HttpPut', 'HttpDelete', 'HttpPatch'}
ROUTE_ROOTS = ('org.springframework.web.bind.annotation', 'io.micronaut.http.annotation', 'javax.ws.rs', 'jakarta.ws.rs',
               'Microsoft.AspNetCore.Mvc')
SERIALISER_MARKS = {
    'JsonProperty': (('com.fasterxml.jackson.annotation', 'Newtonsoft.Json'), 'JsonProperty'),
    'JsonPropertyName': (('System.Text.Json.Serialization',), 'JsonPropertyName'),
    'JsonIgnore': (('com.fasterxml.jackson.annotation', 'System.Text.Json.Serialization'), 'JsonIgnore'),
}
OBJECT_METHODS = {'equals', 'hashCode', 'toString', 'clone', 'finalize', 'Equals', 'GetHashCode', 'ToString', 'MemberwiseClone'}
ACCESSOR = re.compile(r'^(get|set|is|has)[A-Z]')


def no_work(one):
    """Only constructors, accessors and auto-properties: no method does anything else."""
    for function in one.functions:
        if function.type == 'property_declaration' or function in one.creates:
            continue
        if function.type != 'method_declaration':
            return False
        name = function_name(function)
        if name not in OBJECT_METHODS and not ACCESSOR.match(name):
            return False
    return True


def return_candidate(function):
    """The type a method gives back: the item of ResponseEntity<T> / Task<T>, else the type itself."""
    kind = function.child_by_field_name('return_type') or function.child_by_field_name('type')
    if kind is None:
        return ''
    args = generic_arguments(kind)
    if args and base(kind).rsplit('.', 1)[-1] in ('ResponseEntity', 'Task', 'IActionResult'):
        return base(args[0])
    return base(kind)


class DataTransferObjectSign:
    def __init__(self):
        self.lines = {}  # class -> (file, line)
        self.candidates = {}  # class -> True when it holds no work
        self.body_types = {}  # proof name -> set of resolved type names
        self.serialised = {}  # proof name -> set of class names
        self.return_types = set()  # resolved type names given back by handlers

    def read(self, signs, one, source, space):
        self.lines[one.name] = (source.rel, one.node.start_point.row + 1)
        if signs.language.types_of.get(one.node.type) != 'class':
            return
        if any(short in ('Entity', 'Embeddable') for short, _ in resolved_marks(signs, one.node, source, space)):
            return
        if no_work(one):
            self.candidates[one.name] = True
            self.read_serialiser(signs, one, source, space)
        self.read_handlers(signs, one, source, space)

    def read_serialiser(self, signs, one, source, space):
        """A class whose fields carry a serialiser's mark."""
        nodes = [one.node] + [m for m in one.members if m.type in ('field_declaration', 'property_declaration')]
        for node in nodes:
            for short, resolved in resolved_marks(signs, node, source, space):
                entry = SERIALISER_MARKS.get(short)
                if entry and in_roots(resolved, entry[0]):
                    self.serialised.setdefault(entry[1], set()).add(one.name)

    def read_handlers(self, signs, one, source, space):
        """Request-body types of its methods, and the types its handlers give back."""
        class_marks = resolved_marks(signs, one.node, source, space)
        is_controller = any((short == 'RestController' and in_roots(resolved, ('org.springframework.web.bind.annotation',)))
                            or (short == 'ApiController' and in_roots(resolved, ('Microsoft.AspNetCore.Mvc',)))
                            for short, resolved in class_marks)
        for function in one.functions:
            if function.type != 'method_declaration':
                continue
            marks = resolved_marks(signs, function, source, space)
            handler = is_controller or any(short in ROUTE_MARKS and in_roots(resolved, ROUTE_ROOTS) for short, resolved in marks)
            parameters = function.child_by_field_name('parameters')
            for param in parameters.named_children if parameters is not None else []:
                if param.type not in ('formal_parameter', 'parameter'):
                    continue
                for short, resolved in resolved_marks(signs, param, source, space):
                    entry = BODY_MARKS.get(short)
                    if entry and in_roots(resolved, entry[0]):
                        kind = param.child_by_field_name('type')
                        word = base(kind) if kind is not None else ''
                        found = resolve_word(signs, word, source, space)
                        if found:
                            self.body_types.setdefault(entry[1], set()).add(found)
            if handler:
                word = return_candidate(function)
                found = resolve_word(signs, word, source, space) if word else None
                if found:
                    self.return_types.add(found)

    def join(self, signs, types, records):
        def usable(names):
            return {one for one in names if one in types.all and self.candidates.get(one)}

        proofs = [(usable(names), proof) for proof, names in self.body_types.items()]
        proofs += [(usable(names), proof) for proof, names in self.serialised.items()]
        proofs.append((usable(self.return_types), 'handler return'))
        for parts, proof in proofs:
            if len(parts) >= 3:
                first = min(parts, key=lambda one: self.lines.get(one, ('', 1 << 30)))
                rel, line = self.lines.get(first, (types.all[first]['file'], 1))
                add(types.all[first], 'data_transfer_object', proof, rel, line, parts)
                return


SIGN = DataTransferObjectSign
