"""Page Controller: a function answers one request of a page or an action: @router.get('/shops') before it.

The router is an object of a web framework made in this file or taken from another one, so its name does not matter.
GraphQL root operations are the @strawberry.field and kin of a @strawberry.type class, and the
resolve_ fields of a graphene.ObjectType or graphene.Mutation class, the imports resolved.
"""
import ast

from ...sign_groups import add
from ...signs_py import FUNCTIONS

ROUTERS = ('APIRouter', 'FastAPI', 'Flask', 'Blueprint', 'APIBlueprint', 'Starlette', 'Sanic', 'Quart', 'Bottle')
WAYS = ('get', 'post', 'put', 'patch', 'delete', 'head', 'options', 'route', 'api_route', 'websocket')


def router_of(decorator):
    """The router in @router.get('/path'): a call with a way of a request in its name."""
    called = decorator.func if isinstance(decorator, ast.Call) else None
    if isinstance(called, ast.Attribute) and called.attr in WAYS and isinstance(called.value, (ast.Name, ast.Attribute)):
        return called.value
    return None


class Sign:
    """The Page Controller sign of Python."""

    def __init__(self):
        self.routers = {}  # full name of a router -> the class of the framework it is made of
        self.handlers = []  # (router of this file, router by its full name, handler, file, line)
        self.graphql = []  # (framework, handler, file, line) of a GraphQL root operation

    def read(self, reader, tree, module, rel, resolver):
        home = module + '.' if module else ''
        for node in tree.body:
            if isinstance(node, (ast.Assign, ast.AnnAssign)) and isinstance(node.value, ast.Call):
                made = ast.unparse(node.value.func).rpartition('.')[2]
                if made in ROUTERS and resolver.resolve_dotted(node.value.func):
                    for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                        if isinstance(target, ast.Name):
                            self.routers[home + target.id] = made
            if isinstance(node, FUNCTIONS):
                for router in filter(None, map(router_of, node.decorator_list)):
                    own = home + router.id if isinstance(router, ast.Name) else None
                    self.handlers.append((own, resolver.resolve_dotted(router), home + node.name, rel, node.lineno))
        self.read_graphql(reader, module, rel, resolver)

    def read_graphql(self, reader, module, rel, resolver):
        home = module + '.' if module else ''
        for node, full in reader.classes:
            if self.strawberry_class(node, resolver):
                for one in node.body:
                    if isinstance(one, FUNCTIONS) and any(self.strawberry_field(one, resolver) for one in one.decorator_list):
                        self.graphql.append(('strawberry', full + '.' + one.name, rel, one.lineno))
            elif self.graphene_class(node, resolver):
                for one in node.body:
                    if isinstance(one, FUNCTIONS) and one.name.startswith('resolve_'):
                        self.graphql.append(('graphene', full + '.' + one.name, rel, one.lineno))
                    elif isinstance(one, ast.Assign) and isinstance(one.value, ast.Call):
                        resolved = resolver.resolve_dotted(one.value.func)
                        if resolved in ('graphene.Field', 'graphene.List'):
                            for kw in one.value.keywords:
                                if kw.arg == 'resolver' and isinstance(kw.value, ast.Name):
                                    part = resolver.resolve_dotted(kw.value) or home + kw.value.id
                                    self.graphql.append(('graphene', part, rel, one.lineno))

    @staticmethod
    def strawberry_class(node, resolver):
        """A class marked @strawberry.type, the decorator resolved to its module."""
        for decorator in node.decorator_list:
            called = decorator.func if isinstance(decorator, ast.Call) else decorator
            if resolver.resolve_dotted(called) == 'strawberry.type':
                return True
        return False

    @staticmethod
    def strawberry_field(method, resolver):
        """A @strawberry.field or @strawberry.mutation mark, the decorator resolved to its module."""
        called = method.func if isinstance(method, ast.Call) else method
        return resolver.resolve_dotted(called) in ('strawberry.field', 'strawberry.mutation', 'strawberry.subscription')

    @staticmethod
    def graphene_class(node, resolver):
        """A class extending graphene.ObjectType or graphene.Mutation, the base resolved."""
        return any(resolver.resolve_dotted(base) in ('graphene.ObjectType', 'graphene.Mutation') for base in node.bases)

    def join(self, records, types):
        homes = {one['file']: one for one in reversed(records)}
        found = {}
        for own, full, handler, rel, line in self.handlers:
            made = self.routers.get(own) or self.routers.get(full)
            if made:
                found.setdefault(made, []).append((rel, line, handler))
        for framework, handler, rel, line in self.graphql:
            found.setdefault(framework, []).append((rel, line, handler))
        for made, rows in sorted(found.items()):
            parts = {handler for _, _, handler in rows}
            if len(parts) >= 3:
                rel, line, _ = min(rows)
                add(homes[rel], 'page_controller', made, rel, line, parts)


SIGN = Sign
