"""Common part of Page Controller for Java and C#: classes that answer the requests of a web framework.

The code says so itself: a route mark of the framework, its import resolved. The name ending with
Controller proves nothing. One find per framework, its parts are the handlers. GraphQL root operations
are methods, not classes, counted by their methods.
"""
from ...sign_groups import add
from ...trees.marks import in_roots, is_abstract, resolved_marks
from ...trees.nodes import text


class PageControllerBase:
    CLASS_MARKS = {}
    METHOD_MARKS = {}
    GRAPHQL_METHOD_MARKS = {}

    def __init__(self):
        self.handlers = {}  # class -> (file, line, framework)
        self.graphql = []  # (framework, class, method, file, line) of a GraphQL root operation

    def other_framework(self, short, resolved):
        """A framework of one language beyond its own mark table, or None."""
        return None

    def framework_of(self, marks, table):
        """The framework of the first mark in the table whose import says so, or None."""
        for short, resolved in marks:
            entry = table.get(short)
            if entry and in_roots(resolved, entry[0]):
                return entry[1]
            extra = self.other_framework(short, resolved)
            if extra:
                return extra
        return None

    def base_framework(self, signs, one, source, space):
        """A framework class given by the base class of this class, or None."""
        return None

    def read(self, signs, one, source, space):
        if signs.language.types_of.get(one.node.type) != 'class' or is_abstract(one):
            return
        framework = self.framework_of(resolved_marks(signs, one.node, source, space), self.CLASS_MARKS)
        method_frameworks = []
        for function in one.functions:
            if function.type != 'method_declaration':
                continue
            graphql = self.framework_of(resolved_marks(signs, function, source, space), self.GRAPHQL_METHOD_MARKS)
            if graphql:
                self.graphql.append((graphql, one.name, text(function.child_by_field_name('name')), source.rel,
                                     function.start_point.row + 1))
                continue
            found = self.framework_of(resolved_marks(signs, function, source, space), self.METHOD_MARKS)
            if found:
                method_frameworks.append(found)
        if framework is None and method_frameworks:
            framework = method_frameworks[0]
        if framework is None:
            framework = self.base_framework(signs, one, source, space)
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

    def join_minimal_api(self, signs, types, records):
        """A language's own file-level route registration, or none."""
