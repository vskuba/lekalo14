"""C# Page Controller: ASP.NET Core, Razor Pages, minimal API and HotChocolate."""
import re

from ...sign_groups import add
from ...trees.class_signs import walk
from ...trees.marks import in_roots, parent_words, resolve_words
from ...trees.nodes import text
from ._classes import PageControllerBase

CLASS_MARKS = {
    'ApiController': (('Microsoft.AspNetCore.Mvc',), 'ASP.NET Core'),
}
METHOD_MARKS = {
    'HttpGet': (('Microsoft.AspNetCore.Mvc',), 'ASP.NET Core'),
    'HttpPost': (('Microsoft.AspNetCore.Mvc',), 'ASP.NET Core'),
    'HttpPut': (('Microsoft.AspNetCore.Mvc',), 'ASP.NET Core'),
    'HttpDelete': (('Microsoft.AspNetCore.Mvc',), 'ASP.NET Core'),
    'HttpPatch': (('Microsoft.AspNetCore.Mvc',), 'ASP.NET Core'),
}
GRAPHQL_METHOD_MARKS = {
    'Query': (('HotChocolate',), 'HotChocolate'),
    'Mutation': (('HotChocolate',), 'HotChocolate'),
    'Subscription': (('HotChocolate',), 'HotChocolate'),
}
ON_HANDLER = re.compile(r'^On(Get|Post|Put|Delete|Head|Patch|Options)\b')
MINIMAL_MAPS = {'MapGet', 'MapPost', 'MapPut', 'MapDelete', 'MapPatch'}


class PageControllerSign(PageControllerBase):
    CLASS_MARKS = CLASS_MARKS
    METHOD_MARKS = METHOD_MARKS
    GRAPHQL_METHOD_MARKS = GRAPHQL_METHOD_MARKS

    def base_framework(self, signs, one, source, space):
        # a base class of the framework itself: ControllerBase, Controller, PageModel
        framework = None
        for word in parent_words(one.node):
            short = word.rsplit('.', 1)[-1]
            resolved = resolve_words(signs, word, source, space)
            if short in ('ControllerBase', 'Controller') and in_roots(resolved, ('Microsoft.AspNetCore.Mvc',)):
                framework = 'ASP.NET Core'
            elif short == 'PageModel' and in_roots(resolved, ('Microsoft.AspNetCore.Mvc.RazorPages',)):
                if any(re.match(ON_HANDLER, text(f.child_by_field_name('name'))) for f in one.functions):
                    framework = 'Razor'
            # a Spring @Controller only answers through a mapping, which the method marks already say
        return framework

    def join_minimal_api(self, signs, types, records):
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
