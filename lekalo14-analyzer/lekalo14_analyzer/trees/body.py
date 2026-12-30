"""The walk through one function: every node is met by the method of its own name, on_<kind of node>."""
import re

from .nodes import ARITHMETIC, base, chain, has_text, text
from .rules import EVERY


class Body:
    def __init__(self, reader, source, space, r, method, called, fields, held):
        self.reader, self.source, self.space, self.r, self.method, self.called = reader, source, space, r, method, called
        self.known, self.fields, self.count, self.loops, self.shift = dict(fields), set(held), 0, 0, 0
        self.direct, self.rules = reader.direct, reader.rules

    def hit(self, one, node):
        if not self.method:
            return
        r = self.r
        r['hits'].setdefault(self.method, []).append([one, node.start_point.row + 1 + self.shift])
        crit = r['crit'].setdefault(self.method, {})
        crit[one] = crit.get(one, 0) + 1
        r['methods'][self.method] += 1
        r['dec'] += 1

    def use(self, word):
        full = self.reader.find(word, self.source, self.space)
        if full and full != self.r['name']:
            self.r['uses'][full] = self.r['uses'].get(full, 0) + 1
        return full

    def walk(self, node):
        kind, _at = node.type, node.child_by_field_name
        if kind in self.reader.types_of and kind != 'enum_declaration':
            return  # a type inside has its own record
        loop = self.direct.get(kind) == 'loop'
        if kind in self.direct:
            self.hit(self.direct[kind], node)
        see = getattr(self, 'on_' + kind, None)
        if see and see(node):
            return
        self.loops += loop
        for i, one in enumerate(node.children):
            if one.is_named:
                self.walk(one)
        self.loops -= loop

    # decisions

    def on_if_statement(self, node):
        body = node.child_by_field_name('consequence')
        first = body.named_children[0] if body is not None and body.type == 'block' and body.named_children else body
        self.hit('guard' if first is not None and first.type == 'throw_statement' else 'if', node)

    def on_if_expression(self, node):
        at = node.child_by_field_name
        asked, body = text(at('condition')), at('consequence')
        first = text(body.named_children[0]) if body.named_children else ''
        if re.match(r'let\s+(Err|Ok)\b|.*\.is_(err|ok)\(\)$', asked, re.S):
            self.hit('errvalue', node)
        elif re.match(r'return\s+Err\b|panic!|bail!', first):
            self.hit('guard', node)
        elif at('alternative') is not None and node.start_point.row == node.end_point.row:
            self.hit('ternary', node)
        else:
            self.hit('if', node)

    def on_switch_label(self, node):
        if node.named_children:
            self.hit('case', node)

    def on_switch_section(self, node):
        for _ in range(sum(one.type == 'case' for one in node.children)):
            self.hit('case', node)

    def on_switch_expression_arm(self, node):
        if node.named_children[0].type != 'discard':
            self.hit('case', node)

    def on_match_arm(self, node):
        pattern = text(node.child_by_field_name('pattern')).strip()
        if pattern != '_':
            self.hit('errvalue' if re.match(r'Err\b', pattern) else 'case', node)

    def on_match_pattern(self, node):
        if node.child_by_field_name('condition') is not None:
            self.hit('if', node)

    def on_when_clause(self, node):
        self.hit('if', node)

    def on_is_pattern_expression(self, node):
        asked = node.child_by_field_name('pattern')
        inner = asked.named_children[0] if asked.type == 'negated_pattern' else asked
        if inner.type in ('declaration_pattern', 'type_pattern') or inner.type == 'constant_pattern' and re.match(r'[A-Z]\w*$', text(inner)) \
                or inner.type == 'recursive_pattern' and inner.child_by_field_name('type') is not None:
            self.hit('type', node)

    # values

    def on_binary_expression(self, node):
        sign = text(node.child_by_field_name('operator'))
        if sign in ('&&', '||'):
            self.hit('logic', node)
        elif sign == '??':
            self.hit('coalesce', node)
        elif sign in ARITHMETIC:
            self.hit('text' if sign == '+' and has_text(node) else 'calc', node)

    def on_assignment_expression(self, node):
        at = node.child_by_field_name
        left, sign = at('left'), text(at('operator')) or '='
        if sign == '??=':
            self.hit('coalesce', node)
        elif sign in ARITHMETIC:
            self.hit('text' if has_text(at('right')) else 'calc', node)
        filled = node.parent.type == 'initializer_expression'
        names = chain(left)
        if names and not filled and (names[0] in ('this', 'self') and len(names) > 1 or len(names) == 1 and names[0] in self.fields):
            self.hit('state', node)
        if filled:
            self.walk(at('right'))
            return True

    on_compound_assignment_expr = on_assignment_expression

    def on_update_expression(self, node):
        if not self.loops:
            self.hit('calc', node)

    def on_postfix_unary_expression(self, node):
        if text(node)[-2:] in ('++', '--') and not self.loops:
            self.hit('calc', node)

    def on_prefix_unary_expression(self, node):
        if text(node)[:2] in ('++', '--') and not self.loops:
            self.hit('calc', node)

    def on_initializer_expression(self, node):
        if sum(one.type == 'assignment_expression' for one in node.named_children) >= 3:
            self.hit('map', node)

    def on_anonymous_object_creation_expression(self, node):
        if sum(one.type == ',' for one in node.children) >= 2:
            self.hit('map', node)

    def on_field_initializer_list(self, node):
        if sum(one.type in ('field_initializer', 'shorthand_field_initializer') for one in node.named_children) >= 3:
            self.hit('map', node)

    def on_block(self, node):
        """Three setters of one object in a row fill it with data."""
        run, who = 0, None
        for one in node.named_children:
            call = one.named_children[0] if one.type == 'expression_statement' and one.named_children else None
            whose = None
            if call is not None and call.type == 'method_invocation' and re.match(r'set[A-Z]', text(call.child_by_field_name('name'))):
                whose = text(call.child_by_field_name('object'))
            run, who = (run + 1 if whose == who else 1, whose) if whose else (0, None)
            if run == 3:
                self.hit('map', one)

    on_constructor_body = on_block

    def on_local_variable_declaration(self, node):
        kind = base(node.child_by_field_name('type'))
        for one in node.named_children:
            if one.type == 'variable_declarator':
                name, value = text(one.child_by_field_name('name')), one.child_by_field_name('value')
                self.fields.discard(name)
                if kind == 'var':
                    kind = base(value.child_by_field_name('type')) if value is not None and value.type == 'object_creation_expression' else ''
                self.known[name] = kind

    def on_local_declaration_statement(self, node):
        if any(one.type == 'using' for one in node.children):
            self.hit('context', node)

    def on_variable_declaration(self, node):
        kind = node.child_by_field_name('type')
        for one in node.named_children:
            if one.type == 'variable_declarator' and node.parent.type != 'field_declaration':
                name = text(one.child_by_field_name('name'))
                self.fields.discard(name)
                made = next((c for c in one.named_children if c.type == 'object_creation_expression'), None)
                self.known[name] = base(kind) if kind is not None and kind.type != 'implicit_type' else base(made.child_by_field_name('type')) if made else ''

    # marks

    def on_annotation(self, node):
        self.mark(node, node.parent.parent if node.parent.type == 'modifiers' else node.parent)

    on_marker_annotation = on_annotation

    def on_attribute(self, node):
        holder = node.parent
        self.mark(node, holder.parent if holder.type == 'attribute_list' else node)

    def on_attribute_item(self, node):
        if self.method and self.method != 'top level':
            self.hit('mark', node)
        return True

    def mark(self, node, owner):
        word = base(node.child_by_field_name('name')).split('.')[-1]
        for one, sign in self.rules.marks:
            if sign.fullmatch(word):
                self.hit(one, node)
        if owner.type == 'method_declaration' and word != 'Override':
            self.hit('mark', node)

    # calls

    def on_object_creation_expression(self, node):
        word = base(node.child_by_field_name('type'))
        full = self.reader.find(word, self.source, self.space)
        if full in self.reader.kinds and full not in self.r['new']:
            self.r['new'].append(full)
        for one, sign in self.rules.made:
            if sign.fullmatch(word.split('.')[-1]):
                self.hit(one, node)

    def on_struct_expression(self, node):
        full = self.reader.find(base(node.child_by_field_name('name')), self.source, self.space)
        if full in self.reader.kinds and full not in self.r['new']:
            self.r['new'].append(full)

    def on_method_invocation(self, node):
        at = node.child_by_field_name
        self.call(node, chain(at('object')), text(at('name')), len(at('arguments').named_children))
        if at('object') is not None and at('object').type == 'identifier' and text(at('object'))[:1].isupper():
            self.use(text(at('object')))

    def on_invocation_expression(self, node):
        whole = chain(node.child_by_field_name('function'))
        if whole:
            self.call(node, whole[:-1], whole[-1], len(node.child_by_field_name('arguments').named_children))

    def on_call_expression(self, node):
        whole = chain(node.child_by_field_name('function'))
        if whole:
            if whole == ['Err']:
                self.hit('errvalue', node)
            self.call(node, whole[:-1], whole[-1], len(node.child_by_field_name('arguments').named_children))

    def call(self, node, before, name, count):
        own = before in ([], ['this'], ['self'], ['Self'])
        if own and name == self.called and count == self.count:
            self.hit('recursion', node)
        thing = before[-1] if before else ''
        kind = self.known.get(thing, '') if len(before) == 1 or len(before) == 2 and before[0] in ('this', 'self') else ''
        near = {f'{one}.{name}' for one in (thing, kind.split('.')[-1]) if one}
        first = self.known.get(next((one for one in before if one not in ('this', 'self')), ''), '')
        wide = near | {f'{one}.{name}' for one in before + [first.split('.')[-1]] if one}
        found = [one for one, sign in self.rules.last if any(sign.fullmatch(x) for x in near)]
        found += [one for one, sign in self.rules.chain if any(sign.fullmatch(x) for x in wide)]
        found += [one for one, sign in self.rules.name + EVERY.name if sign.fullmatch(name)]
        if name in self.reader.replies.get('' if own else thing, ()):
            found.append('reply')
        if {'store', 'sql'} & set(found) and 'collect' in found:
            found.remove('collect')  # the database picks the rows, not the code
        if 'regex' in found and 'text' in found:
            found.remove('text')
        if thing[:1].isupper() and thing != 'Self':
            found.append('static')
        for one in dict.fromkeys(found):
            self.hit(one, node)

    def on_macro_invocation(self, node):
        """The text inside a macro is not a tree yet: it is read as values, then as blocks."""
        name = base(node.child_by_field_name('macro')).split('.')[-1]
        if name in self.reader.macros:
            self.hit(self.reader.macros[name], node)
        for one in node.named_children:
            if one.type == 'token_tree':
                self.inside(one)
        return True

    def inside(self, tokens):
        data = tokens.text
        for start, end in ((b'fn f(){f(', b')}'), (b'fn f(){', b'}')):
            tree = self.reader.parser.parse(start + data[1:-1] + end).root_node
            if not tree.has_error:
                before, self.shift = self.shift, self.shift + tokens.start_point.row
                body = tree.named_children[0].child_by_field_name('body')
                for one in body.named_children:
                    whole = one.named_children[0] if start.endswith(b'f(') and one.named_children else one
                    if start.endswith(b'f('):
                        whole = whole if whole.type == 'call_expression' else one
                        for c in whole.child_by_field_name('arguments').named_children if whole.type == 'call_expression' else [whole]:
                            self.walk(c)
                    else:
                        self.walk(whole)
                self.shift = before
                return
        for one in tokens.named_children:
            if one.type == 'token_tree':
                self.inside(one)

    # names of types

    def on_type_identifier(self, node):
        self.use(text(node))

    def on_scoped_type_identifier(self, node):
        self.use(base(node))
        return self.reader.by_path

    def on_scoped_identifier(self, node):
        if self.reader.by_path:
            parts = base(node).split('.')
            full = self.reader.find('.'.join(parts), self.source, self.space)
            if full is None and len(parts) > 1:
                full = self.reader.find('.'.join(parts[:-1]), self.source, self.space)
            if full and full != self.r['name']:
                self.r['uses'][full] = self.r['uses'].get(full, 0) + 1
            return True

    def on_identifier(self, node):
        word = text(node)
        if self.reader.capital_names:
            holder = node.parent
            if holder.child_by_field_name('name') != node and word[:1].isupper():
                self.use(word)
        elif self.reader.by_path and node.parent.type in ('call_expression', 'generic_function') and node.parent.child_by_field_name('function') == node:
            if word not in ('Ok', 'Err', 'Some'):
                self.use(word)
