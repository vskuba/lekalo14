"""Java Page Controller: Spring, JAX-RS, Micronaut, Quarkus and Spring GraphQL."""
from ...trees.marks import in_roots
from ._classes import PageControllerBase

# (mark short name, roots) -> framework. Class-level marks register the class itself;
# method-level marks register the class through its handlers.
CLASS_MARKS = {
    'RestController': (('org.springframework.web.bind.annotation',), 'Spring'),
    'Path': (('javax.ws.rs', 'jakarta.ws.rs'), 'JAX-RS'),
    'Controller': (('io.micronaut.http.annotation',), 'Micronaut'),
}
METHOD_MARKS = {
    'GetMapping': (('org.springframework.web.bind.annotation',), 'Spring'),
    'PostMapping': (('org.springframework.web.bind.annotation',), 'Spring'),
    'PutMapping': (('org.springframework.web.bind.annotation',), 'Spring'),
    'DeleteMapping': (('org.springframework.web.bind.annotation',), 'Spring'),
    'PatchMapping': (('org.springframework.web.bind.annotation',), 'Spring'),
    'RequestMapping': (('org.springframework.web.bind.annotation',), 'Spring'),
    'Path': (('javax.ws.rs', 'jakarta.ws.rs'), 'JAX-RS'),
    'Get': (('io.micronaut.http.annotation',), 'Micronaut'),
    'Post': (('io.micronaut.http.annotation',), 'Micronaut'),
    'Put': (('io.micronaut.http.annotation',), 'Micronaut'),
    'Delete': (('io.micronaut.http.annotation',), 'Micronaut'),
    'Patch': (('io.micronaut.http.annotation',), 'Micronaut'),
}
GRAPHQL_METHOD_MARKS = {
    'QueryMapping': (('org.springframework.graphql.data.method.annotation',), 'Spring GraphQL'),
    'MutationMapping': (('org.springframework.graphql.data.method.annotation',), 'Spring GraphQL'),
    'SubscriptionMapping': (('org.springframework.graphql.data.method.annotation',), 'Spring GraphQL'),
}
# a class-level Path of Quarkus is a route of Quarkus, not of JAX-RS
QUARKUS_ROOTS = ('io.quarkus',)


class PageControllerSign(PageControllerBase):
    CLASS_MARKS = CLASS_MARKS
    METHOD_MARKS = METHOD_MARKS
    GRAPHQL_METHOD_MARKS = GRAPHQL_METHOD_MARKS

    def other_framework(self, short, resolved):
        if short == 'Path' and in_roots(resolved, QUARKUS_ROOTS):
            return 'Quarkus'
        return None


SIGN = PageControllerSign
