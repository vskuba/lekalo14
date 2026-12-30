"""Page Controller: three or more functions answer the requests of a web framework.

Axum is known by Router::route with get(handler), actix-web by #[get] or web::get().to(handler),
rocket by #[get], and warp only by a plain path filter that maps to the handler. The crate
must be imported, so a same-named mark of another library proves nothing.
utoipa declares a handler with #[utoipa::path(...)] and registers it in routes!(...): both
name the same function, counted once. async-graphql root operations are the methods of an
impl under #[Object], #[Query], #[Mutation] or #[Subscription].
"""
import re

from ...trees.rust_signs import add, method_of, test_marked, text, uses_crate, walk

AXUM_VERBS = {'get', 'post', 'put', 'delete', 'patch', 'head', 'options', 'trace', 'any'}
ACTIX_VERBS = {'get', 'post', 'put', 'delete', 'patch', 'head', 'options'}
ROCKET_ATTR = re.compile(r'#\[\s*(get|post|put|delete|patch|head|options|route)\s*\(')
WARP_VERBS = {'get', 'post', 'put', 'delete', 'patch', 'head', 'options'}


def attrs_of(node):
    """The attribute nodes directly above one item."""
    out = []
    before = node.prev_named_sibling
    while before is not None and before.type in ('attribute_item', 'line_comment', 'block_comment'):
        if before.type == 'attribute_item':
            out.append(before)
        before = before.prev_named_sibling
    return out


def handler_name(signs, node, source):
    """The full name of a named handler, or nothing for a closure or a value."""
    if node is None:
        return ''
    while node is not None and node.type in ('reference_expression', 'parenthesized_expression'):
        node = node.child_by_field_name('value') or (node.named_children[0] if node.named_children else None)
    if node is None or node.type not in ('identifier', 'scoped_identifier'):
        return ''
    word = text(node).replace('::', '.')
    full = signs.resolve_fn(word, source, source.space)
    # an unknown name keeps its path: two handlers called delete are two handlers
    return full or word


def axum_router(signs, node, source, variables):
    """Whether a value is a Router of axum, possibly already chained with route or merge."""
    if node is None:
        return False
    while node is not None and node.type in ('reference_expression', 'parenthesized_expression', 'try_expression'):
        node = node.child_by_field_name('value') or (node.named_children[0] if node.named_children else None)
    if node is None:
        return False
    if node.type == 'identifier':
        return text(node) in variables
    if node.type != 'call_expression':
        return False
    word, receiver, _args = method_of(node)
    function = node.child_by_field_name('function')
    if word == 'new' and function is not None and text(function).replace(' ', '').endswith('Router::new'):
        return True
    if word in {'route', 'nest', 'nest_service', 'merge', 'fallback', 'fallback_service', 'layer', 'route_layer',
                'with_state', 'boxed'}:
        return axum_router(signs, receiver, source, variables)
    return False


def route_handlers(signs, node, source):
    """The named handlers in an axum MethodRouter expression: get(a).post(b)."""
    if node is None:
        return []
    while node is not None and node.type in ('reference_expression', 'parenthesized_expression'):
        node = node.child_by_field_name('value') or (node.named_children[0] if node.named_children else None)
    if node is None or node.type != 'call_expression':
        return []
    word, receiver, args = method_of(node)
    out = []
    if word in AXUM_VERBS and args:
        name = handler_name(signs, args[0], source)
        if name:
            out.append(name)
    elif word in {'with_state', 'layer', 'route_layer'} and receiver is not None:
        out += route_handlers(signs, receiver, source)
        return out
    if receiver is not None and receiver.type == 'call_expression':
        out += route_handlers(signs, receiver, source)
    return out


class PageControllerSign:
    def __init__(self):
        self.rows = []  # (framework, source, line, handler)
        self.utoipa = []  # (source, line, handler) of a function under #[utoipa::path]
        self.registrations = []  # (source, line, word) of a handler named in routes!
        self.graphql = []  # (framework, source, line, handler) of async-graphql root methods

    def read(self, signs, source):
        has_axum = uses_crate(source, 'axum')
        has_actix = uses_crate(source, 'actix_web')
        has_rocket = uses_crate(source, 'rocket')
        has_warp = uses_crate(source, 'warp')
        for one_source, _space, function, _record in signs.functions:
            if one_source is not source or test_marked(function):
                continue
            if has_actix or has_rocket:
                for attr in attrs_of(function):
                    if not ROCKET_ATTR.search(text(attr)):
                        continue
                    handler = handler_name(signs, function.child_by_field_name('name'), source)
                    if not handler:
                        continue
                    if has_rocket:
                        self.rows.append(('rocket', source, function.start_point.row + 1, handler))
                    elif has_actix:
                        self.rows.append(('actix-web', source, function.start_point.row + 1, handler))
                    break
            if not (has_axum or has_actix or has_warp):
                continue
            body = signs.body(function)
            if body is None:
                continue
            variables = set()
            for one in walk(body):
                if one.type == 'let_declaration' and has_axum:
                    pattern = one.child_by_field_name('pattern')
                    value = one.child_by_field_name('value')
                    if pattern is not None and pattern.type == 'identifier' and axum_router(signs, value, source, variables):
                        variables.add(text(pattern))
                if one.type != 'call_expression' or test_marked(one):
                    continue
                if has_axum:
                    word, receiver, args = method_of(one)
                    if word == 'route' and len(args) >= 2 and axum_router(signs, receiver, source, variables):
                        line = one.start_point.row + 1
                        for handler in route_handlers(signs, args[1], source):
                            self.rows.append(('axum', source, line, handler))
                if has_actix:
                    word, _receiver, args = method_of(one)
                    if word == 'to' and args:
                        inner = one.child_by_field_name('function')
                        if inner is not None and inner.type == 'field_expression':
                            before = inner.child_by_field_name('value')
                            if before is not None and before.type == 'call_expression':
                                verb, _r, verb_args = method_of(before)
                                if verb in ACTIX_VERBS and not verb_args:
                                    name = handler_name(signs, args[0], source)
                                    if name:
                                        self.rows.append(('actix-web', source, one.start_point.row + 1, name))
                if has_warp:
                    word, _receiver, args = method_of(one)
                    if word not in ('map', 'and_then') or not args:
                        continue
                    if not self.plain_warp(one):
                        continue
                    name = handler_name(signs, args[-1], source)
                    if name:
                        self.rows.append(('warp', source, one.start_point.row + 1, name))
        self.read_utoipa(signs, source)
        self.read_graphql(signs, source)

    @staticmethod
    def utoipa_path(source, attr):
        """A #[utoipa::path(...)] mark, or a bare #[path(...)] with `use utoipa::path` in the file."""
        raw = text(attr)
        found = re.match(r'#\s*\[\s*(utoipa\s*::\s*)?path\b', raw)
        if not found:
            return False
        if found.group(1):
            return True
        return re.search(r'\buse\s+utoipa\s*::\s*(?:path\b|\{[^}]*\bpath\b)', text(source.tree)) is not None

    def utoipa_function(self, signs, source, space, function):
        if not any(self.utoipa_path(source, attr) for attr in attrs_of(function)):
            return
        name = function.child_by_field_name('name')
        word = text(name) if name is not None else ''
        if word:
            self.utoipa.append((source, function.start_point.row + 1, signs.resolve_fn(word, source, space) or word))

    @staticmethod
    def utoipa_routes_macro(source, node):
        """A routes!(...) call of utoipa_axum in a file that builds an OpenApiRouter."""
        macro = node.child_by_field_name('macro')
        name = text(macro).replace(' ', '') if macro is not None else ''
        if name == 'utoipa_axum::routes':
            return True
        if name != 'routes':
            return False
        raw = text(source.tree)
        if 'OpenApiRouter' not in raw:
            return False
        return re.search(r'\buse\s+utoipa_axum\s*::\s*(?:routes\b|\{[^}]*\broutes\b)', raw) is not None

    def read_utoipa(self, signs, source):
        for one_source, space, function, _record in signs.functions:
            if one_source is not source or test_marked(function):
                continue
            self.utoipa_function(signs, source, space, function)
            body = signs.body(function)
            if body is None:
                continue
            for node in walk(body):
                if node.type == 'function_item' and not test_marked(node):
                    self.utoipa_function(signs, source, space, node)
        if 'routes' not in text(source.tree):
            return
        for node in walk(source.tree):
            if node.type != 'macro_invocation' or not self.utoipa_routes_macro(source, node):
                continue
            token = next((child for child in node.named_children if child.type == 'token_tree'), None)
            if token is None:
                continue
            body = text(token)
            if body.startswith('(') and body.endswith(')'):
                body = body[1:-1]
            for part in body.split(','):
                word = part.strip()
                if not re.match(r'^[A-Za-z_]\w*(?:\s*::\s*[A-Za-z_]\w*)*$', word):
                    continue
                self.registrations.append((source, node.start_point.row + 1, re.sub(r'\s+', '', word).replace('::', '.')))

    @staticmethod
    def graphql_attr(source, attr):
        """An async-graphql root mark: #[Object], #[Query], #[Mutation] or #[Subscription]."""
        raw = text(attr)
        found = re.match(r'#\s*\[\s*(async_graphql\s*::\s*)?(Object|Query|Mutation|Subscription)\b', raw)
        if not found:
            return False
        return bool(found.group(1)) or uses_crate(source, 'async_graphql')

    def read_graphql(self, signs, source):
        for info in signs.file_impls.get(source, ()):
            if not any(self.graphql_attr(source, attr) for attr in attrs_of(info.node)):
                continue
            for function in info.functions:
                if test_marked(function):
                    continue
                name = text(function.child_by_field_name('name'))
                if name in ('new', 'default', 'from'):
                    continue
                self.graphql.append(('async-graphql', source, function.start_point.row + 1,
                                     signs.fn_full(source, function, info.record)))

    def plain_warp(self, call):
        """A plain warp chain: path and one method under and, ending in map or and_then."""
        seen_path, seen_verb = False, False
        for one in walk(call):
            if one.type != 'call_expression':
                continue
            word, _receiver, _args = method_of(one)
            function = one.child_by_field_name('function')
            function_text = text(function).replace(' ', '') if function is not None else ''
            if word in ('or', 'recover', 'boxed', 'untuple', 'unify', 'flatten'):
                return False
            if function_text.endswith('warp::path') or function_text.endswith('warp::path!'):
                seen_path = True
            if function_text in ('warp::get', 'warp::post', 'warp::put', 'warp::delete', 'warp::patch',
                                 'warp::head', 'warp::options'):
                seen_verb = True
        return seen_path and seen_verb

    def join(self, signs, records):
        already = {handler for _framework, _source, _line, handler in self.rows}
        found = {}
        for framework, source, line, handler in self.rows:
            found.setdefault(framework, []).append((source.rel, line, handler, source))
        self.join_utoipa(signs, records, already, found)
        self.join_graphql(signs, records, already, found)
        for framework, rows in found.items():
            parts = sorted({handler for _rel, _line, handler, _source in rows})
            if len(parts) < 3:
                continue
            rows.sort(key=lambda one: (one[0], one[1], one[2]))
            rel, line, _handler, source = rows[0]
            record = signs.language.at(source)
            if record in records:
                add(records[record], 'page_controller', framework, rel, line, parts)

    @staticmethod
    def http_framework(signs):
        """The HTTP framework of the project: utoipa only declares the route."""
        for crate, label in (('axum', 'axum'), ('actix_web', 'actix-web'), ('rocket', 'rocket'), ('warp', 'warp')):
            if any(uses_crate(source, crate) for source in signs.language.sources):
                return label
        return 'utoipa'

    def join_utoipa(self, signs, records, already, found):
        counted = set(already)
        declared = {}
        for source, line, handler in self.utoipa:
            if handler in counted:
                continue
            declared.setdefault(handler, (source, line))
            counted.add(handler)
        for source, line, word in self.registrations:
            target = signs.resolve_fn(word, source, source.space) or word
            if target in counted or ('.' in target and any(one.endswith('.' + target) for one in counted)):
                continue
            declared[target] = (source, line)
            counted.add(target)
        if not declared:
            return
        framework = self.http_framework(signs)
        found.setdefault(framework, []).extend(
            (source.rel, line, handler, source) for handler, (source, line) in declared.items())

    def join_graphql(self, signs, records, already, found):
        counted = set(already)
        rows = []
        for framework, source, line, handler in self.graphql:
            if handler in counted:
                continue
            counted.add(handler)
            rows.append((framework, source, line, handler))
        for framework, source, line, handler in rows:
            found.setdefault(framework, []).append((source.rel, line, handler, source))


SIGN = PageControllerSign
