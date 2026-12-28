"""Page Controller: a function answers one request of a page or an action: @router.get('/shops') before it.

The router is an object of a web framework made in this file or taken from another one, so its name does not matter.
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

    def join(self, records, types):
        homes = {one['file']: one for one in reversed(records)}
        found = {}
        for own, full, handler, rel, line in self.handlers:
            made = self.routers.get(own) or self.routers.get(full)
            if made:
                found.setdefault(made, []).append((rel, line, handler))
        for made, rows in sorted(found.items()):
            parts = {handler for _, _, handler in rows}
            if len(parts) >= 3:
                rel, line, _ = min(rows)
                add(homes[rel], 'page_controller', made, rel, line, parts)
