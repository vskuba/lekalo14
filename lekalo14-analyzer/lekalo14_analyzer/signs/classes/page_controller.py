"""Page Controller for Java and C#: classes that answer the requests of a web framework.

The code says so itself: a route mark or a registration of the route with the framework, its import resolved.
The name ending with Controller proves nothing. One find per framework, its parts are the handlers.
GraphQL root operations are methods, not classes: @QueryMapping and its kin in Spring, and
[Query] and its kin of HotChocolate, counted by their methods.
"""
import re

from ...sign_groups import add
from ...trees.class_signs import walk
from ...trees.nodes import text
from ._marks import in_roots, is_abstract, parent_words, resolve_words, resolved_marks

# (mark short name, roots) -> framework. Class-level marks register the class itself;
# method-level marks register the class through its handlers.
CLASS_MARKS = {
    'RestController': (('org.springframework.web.bind.annotation',), 'Spring'),
    'ApiController': (('Microsoft.AspNetCore.Mvc',), 'ASP.NET Core'),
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
    'HttpGet': (('Microsoft.AspNetCore.Mvc',), 'ASP.NET Core'),
    'HttpPost': (('Microsoft.AspNetCore.Mvc',), 'ASP.NET Core'),
    'HttpPut': (('Microsoft.AspNetCore.Mvc',), 'ASP.NET Core'),
    'HttpDelete': (('Microsoft.AspNetCore.Mvc',), 'ASP.NET Core'),
    'HttpPatch': (('Microsoft.AspNetCore.Mvc',), 'ASP.NET Core'),
}
GRAPHQL_METHOD_MARKS = {
    'QueryMapping': (('org.springframework.graphql.data.method.annotation',), 'Spring GraphQL'),
    'MutationMapping': (('org.springframework.graphql.data.method.annotation',), 'Spring GraphQL'),
    'SubscriptionMapping': (('org.springframework.graphql.data.method.annotation',), 'Spring GraphQL'),
    'Query': (('HotChocolate',), 'HotChocolate'),
    'Mutation': (('HotChocolate',), 'HotChocolate'),
    'Subscription': (('HotChocolate',), 'HotChocolate'),
}
# a class-level Path of Quarkus is a route of Quarkus, not of JAX-RS
QUARKUS_ROOTS = ('io.quarkus',)
ON_HANDLER = re.compile(r'^On(Get|Post|Put|Delete|Head|Patch|Options)\b')
MINIMAL_MAPS = {'MapGet', 'MapPost', 'MapPut', 'MapDelete', 'MapPatch'}


def framework_of(marks, table):
    """The framework of the first mark in the table whose import says so, or None."""
    for short, resolved in marks:
        entry = table.get(short)
        if entry and in_roots(resolved, entry[0]):
            return entry[1]
        if short == 'Path' and in_roots(resolved, QUARKUS_ROOTS):
            return 'Quarkus'
    return None


class PageControllerSign:
    def __init__(self):
        self.handlers = {}  # class -> (file, line, framework)
        self.graphql = []  # (framework, class, method, file, line) of a GraphQL root operation

    def read(self, signs, one, source, space):
        if signs.language.types_of.get(one.node.type) != 'class' or is_abstract(one):
            return
        framework = framework_of(resolved_marks(signs, one.node, source, space), CLASS_MARKS)
        method_frameworks = []
        for function in one.functions:
            if function.type != 'method_declaration':
                continue
            graphql = framework_of(resolved_marks(signs, function, source, space), GRAPHQL_METHOD_MARKS)
            if graphql:
                self.graphql.append((graphql, one.name, text(function.child_by_field_name('name')), source.rel,
                                     function.start_point.row + 1))
                continue
            found = framework_of(resolved_marks(signs, function, source, space), METHOD_MARKS)
            if found:
                method_frameworks.append(found)
        if framework is None and method_frameworks:
            framework = method_frameworks[0]
        if framework is None:
            # a base class of the framework itself: ControllerBase, Controller, PageModel
            for word in parent_words(one.node):
                short = word.rsplit('.', 1)[-1]
                resolved = resolve_words(signs, word, source, space)
                if short in ('ControllerBase', 'Controller') and in_roots(resolved, ('Microsoft.AspNetCore.Mvc',)):
                    framework = 'ASP.NET Core'
                elif short == 'PageModel' and in_roots(resolved, ('Microsoft.AspNetCore.Mvc.RazorPages',)):
                    if any(re.match(ON_HANDLER, text(f.child_by_field_name('name'))) for f in one.functions):
                        framework = 'Razor'
            # a Spring @Controller only answers through a mapping, which the method marks already say
        if framework:
            self.handlers[one.name] = (source.rel, one.node.start_point.row + 1, framework)

    def join(self, signs, types, records):
        by_framework = {}
        for name, (rel, line, framework) in self.handlers.items():
            if name in types.all:
                by_framework.setdefault(framework, []).append((rel, line, name))
        for framework, rows in sorted(by_framework.items()):
            if len({name for _, _, name in rows}) >= 3:
                rel, line, _ = min(rows)
                first = min((name for _, _, name in rows), key=lambda name: (types.all[name]['file'], self.handlers[name][1]))
                add(types.all[first], 'page_controller', framework, self.handlers[first][0], self.handlers[first][1],
                    {name for _, _, name in rows})
        self.join_graphql(signs, types, records)
        self.join_minimal_api(signs, types, records)

    def join_graphql(self, signs, types, records):
        """GraphQL root operations: three or more methods of the framework, in one find."""
        by_framework = {}
        for framework, name, method, rel, line in self.graphql:
            if name in types.all:
                by_framework.setdefault(framework, []).append((rel, line, name + '.' + method, name))
        for framework, rows in sorted(by_framework.items()):
            if len({part for _, _, part, _ in rows}) >= 3:
                rel, line, _part, name = min(rows)
                add(types.all[name], 'page_controller', framework, rel, line, {part for _, _, part, _ in rows})

    @staticmethod
    def join_minimal_api(signs, types, records):
        """C# minimal API: app.MapGet('/...') at the top level of a file, three or more in one file."""
        for source in signs.language.sources:
            if not source.rel.endswith('.cs'):
                continue
            if not any(wide.lstrip('*').startswith('Microsoft.AspNetCore.Builder') for wide in source.wide):
                continue
            rows = []
            for node in walk(source.tree):
                if node.type != 'invocation_expression':
                    continue
                function = node.child_by_field_name('function')
                if function is None or function.type != 'member_access_expression':
                    continue
                name = text(function.child_by_field_name('name'))
                if name not in MINIMAL_MAPS:
                    continue
                target = function.child_by_field_name('expression')
                if target is None or text(target) != 'app':
                    continue
                args = node.child_by_field_name('arguments')
                route = ''
                if args is not None and args.named_children:
                    first = args.named_children[0]
                    if first.type in ('string_literal', 'interpolated_string_expression'):
                        route = text(first).strip('"').strip("'")
                module = source.rel.removesuffix('.cs').replace('/', '.')
                part = f'{module}:{route}' if route else f'{module}.{name}@{node.start_point.row + 1}'
                rows.append((node.start_point.row + 1, part))
            if len(rows) >= 3:
                home = next((one for one in records if one['file'] == source.rel and one['kind'] == 'module'), None)
                if home is not None:
                    add(home, 'page_controller', 'Microsoft.AspNetCore.Builder', source.rel, rows[0][0],
                        {part for _, part in rows})


SIGN = PageControllerSign
