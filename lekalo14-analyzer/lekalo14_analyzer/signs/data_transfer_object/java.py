"""Java Data Transfer Object: Spring, Micronaut and JAX-RS request bodies and handler answers."""
from ...trees.marks import in_roots
from ._classes import DataTransferObjectBase


class DataTransferObjectSign(DataTransferObjectBase):
    BODY_MARKS = {
        'RequestBody': (('org.springframework.web.bind.annotation', 'io.micronaut.http.annotation', 'jakarta.ws.rs'), 'RequestBody'),
    }
    ROUTE_MARKS = {'GetMapping', 'PostMapping', 'PutMapping', 'DeleteMapping', 'PatchMapping', 'RequestMapping', 'Path',
                   'Get', 'Post', 'Put', 'Delete', 'Patch'}
    ROUTE_ROOTS = ('org.springframework.web.bind.annotation', 'io.micronaut.http.annotation', 'javax.ws.rs', 'jakarta.ws.rs')
    SERIALISER_MARKS = {
        'JsonProperty': (('com.fasterxml.jackson.annotation',), 'JsonProperty'),
        'JsonIgnore': (('com.fasterxml.jackson.annotation',), 'JsonIgnore'),
    }
    RETURN_WRAPPERS = ('ResponseEntity',)

    def is_controller(self, class_marks):
        return any(short == 'RestController' and in_roots(resolved, ('org.springframework.web.bind.annotation',))
                   for short, resolved in class_marks)


SIGN = DataTransferObjectSign
