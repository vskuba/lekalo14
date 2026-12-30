"""Template method for Java and C#: a ready method of an abstract parent calls on itself a
method abstract in the parent, and two or more children of the project write that step."""
from ...sign_groups import add
from ...trees.class_signs import (CREATES, Call, bare, function_name, is_abstract_function,
                                  marks, return_type, return_values, steps_of, walk)
from ...trees.nodes import base, given, text


class TemplateMethodSign:
    def __init__(self):
        self.classes = {}  # class -> {'abstract': set, 'methods': {name: body kind}}
        self.templates = {}  # parent -> {template method: [(step, line)]}

    def read(self, signs, one, source, space):
        funcs = {}
        for function in one.functions:
            if function in one.creates:
                continue
            funcs.setdefault(function_name(function), function)
        abstract, methods = set(), {}
        for name, function in funcs.items():
            if is_abstract_function(function):
                abstract.add(name)
                methods[name] = 'abstract'
            else:
                methods[name] = self.classify(function, funcs, set())
        self.classes[one.name] = {'abstract': abstract, 'methods': methods}
        if not abstract or signs.language.types_of.get(one.node.type) != 'class':
            return
        for name, function in funcs.items():
            if name in abstract or 'static' in marks(function):
                continue
            steps = steps_of(function)
            if len(steps) == 1 and steps[0].type == 'return_statement':
                continue  # returning the step's answer is delegation, not a skeleton
            if len(steps) == 1:
                value = steps[0]
                while value.type == 'member_access_expression' and value.named_children:
                    value = value.named_children[0]
                if value.type in ('method_invocation', 'invocation_expression') and Call(value).name in abstract:
                    continue  # an arrow body that is only the step call
            calls, all_on_itself = [], True
            for node in walk(function):
                if node.type in ('method_invocation', 'invocation_expression'):
                    call = Call(node)
                    if call.name in abstract:
                        if call.on_itself:
                            calls.append((call.name, node.start_point.row + 1))
                        else:
                            all_on_itself = False
            if calls:
                self.templates.setdefault(one.name, {}).setdefault(name, {
                    'calls': calls, 'all_on_itself': all_on_itself,
                    'own': self.has_own_statements(function, {c[0] for c in calls})})

    def classify(self, function, funcs, seen):
        """abstract | empty | new | factory | literal | other"""
        if is_abstract_function(function):
            return 'abstract'
        arrow = next((one for one in function.named_children if one.type == 'arrow_expression_clause'), None)
        if arrow is not None and arrow.named_children:
            value = bare(arrow.named_children[0])
            if value is not None and value.type in CREATES:
                return 'new'
            if self.is_literal(value):
                return 'literal'
            return 'other'
        steps = steps_of(function)
        if not steps:
            return 'empty'
        returns = [one for one in steps if one.type == 'return_statement']
        if len(steps) == 1 and returns:
            value = bare(returns[0].named_children[0]) if returns[0].named_children else None
            if value is not None and value.type in ('method_invocation', 'invocation_expression'):
                call = Call(value)
                if call.object is not None and call.object.type == 'identifier' and not call.on_itself:
                    return 'factory'  # one return of a static factory call
            if self.is_literal(value):
                return 'literal'
            if value is not None and value.type in ('field_access', 'member_access_expression', 'identifier'):
                return 'read'  # a getter that only reads a field or passes an argument on
        if self.is_read_body(function):
            return 'read'
        if not any(one.type == 'return_statement' and one.named_children for one in steps):
            return 'other'
        if self.returns_new(function, funcs, seen):
            return 'new'
        return 'other'

    @staticmethod
    def is_read_body(function):
        """A getter body: at most two steps, no call takes a parameter, nothing new is returned."""
        steps = [s for s in steps_of(function) if s.type not in ('line_comment', 'block_comment')]
        if len(steps) > 2:
            return False
        if any(s.type == 'expression_statement' and s.named_children
               and s.named_children[0].type in ('method_invocation', 'invocation_expression') for s in steps):
            return False  # a call of its own, not just reading state
        params = {name for name, _ in given(function.child_by_field_name('parameters'))}
        for node in walk(function):
            if node.type in ('method_invocation', 'invocation_expression'):
                call = Call(node)
                if any(a.type == 'identifier' and text(a) in params for a in call.args):
                    return False
            if node.type == 'return_statement' and node.named_children:
                value = bare(node.named_children[0])
                if value is not None and value.type in CREATES:
                    return False
                if value is not None and value.type in ('method_invocation', 'invocation_expression') \
                        and Call(value).object is not None and Call(value).object.type in CREATES:
                    return False  # made by a call on a new thing
                if value is not None and value.type not in ('field_access', 'member_access_expression',
                        'identifier', 'cast_expression', 'method_invocation', 'invocation_expression',
                        'null_literal', 'boolean_literal', 'integer_literal', 'decimal_integer_literal',
                        'decimal_literal', 'real_literal', 'string_literal', 'default_expression',
                        'ternary_expression', 'conditional_expression', 'parenthesized_expression',
                        'binary_expression'):
                    return False
                if value is not None and value.type == 'binary_expression' \
                        and not any(c.type == 'null_literal' for c in value.named_children):
                    return False
        return True

    def returns_new(self, function, funcs, seen):
        """Every answer is a new object, possibly through a local or a helper of the same class."""
        key = function_name(function)
        if key in seen:
            return False
        seen = seen | {key}
        returns = return_values(function)
        if not returns:
            return False
        if all(bare(v) is not None and bare(v).type in CREATES for v in returns):
            return True
        if any(bare(v) is None or (bare(v).type not in CREATES
                                   and bare(v).type not in ('method_invocation', 'invocation_expression', 'identifier'))
               for v in returns):
            return False
        made = {}
        for node in walk(function):
            if node.type == 'variable_declarator':
                nm = text(node.child_by_field_name('name'))
                if nm:
                    made[nm] = self.is_new_value(node.child_by_field_name('value'), funcs, seen, made)
            elif node.type == 'assignment_expression':
                left = node.child_by_field_name('left')
                if left is not None and left.type == 'identifier':
                    made[text(left)] = self.is_new_value(node.child_by_field_name('right'), funcs, seen, made)
        return all(self.is_new_value(value, funcs, seen, made) for value in returns)

    def is_new_value(self, node, funcs, seen, made):
        node = bare(node)
        if node is None:
            return False
        if node.type in CREATES:
            return True
        if node.type in ('method_invocation', 'invocation_expression'):
            call = Call(node)
            if call.on_itself and call.name in funcs:
                return self.returns_new(funcs[call.name], funcs, seen)
            return False
        if node.type == 'identifier':
            return bool(made.get(text(node)))
        return False

    @staticmethod
    def is_literal(node):
        if node is None:
            return False
        if node.type in ('null_literal', 'boolean_literal', 'string_literal', 'integer_literal',
                         'decimal_integer_literal', 'decimal_literal', 'real_literal', 'default_expression'):
            return True
        if node.type in ('field_access', 'member_access_expression'):
            # a class constant: X.CONSTANT, with no call on the way
            return True
        if node.type == 'unary_expression' and node.named_children:
            return TemplateMethodSign.is_literal(node.named_children[-1])
        if node.type == 'prefix_unary_expression' and node.named_children:
            return TemplateMethodSign.is_literal(node.named_children[-1])
        return False

    @staticmethod
    def has_own_statements(function, step_names):
        """Statements of the skeleton that are not plain wrapping of arguments."""
        steps = steps_of(function)
        if not steps:
            return False
        for step in steps:
            if step.type in ('line_comment', 'block_comment'):
                continue
            if step.type in ('method_invocation', 'invocation_expression') and Call(step).name in step_names:
                continue  # an arrow body that is only the step call
            if step.type == 'expression_statement' and step.named_children:
                inner = step.named_children[0]
                if inner.type in ('method_invocation', 'invocation_expression') and Call(inner).name in step_names:
                    continue  # the step call itself
                return True
            if step.type == 'return_statement' and step.named_children:
                value = bare(step.named_children[0])
                if value is not None and value.type in ('method_invocation', 'invocation_expression') \
                        and Call(value).name in step_names:
                    continue  # returning the step's answer
                return True
            if step.type in ('variable_declarator', 'local_variable_declaration'):
                declarator = step if step.type == 'variable_declarator' else next(
                    (c for c in step.named_children if c.type == 'variable_declarator'), None)
                if declarator is None:
                    return True
                value = declarator.child_by_field_name('value')
                if value is not None and value.type in CREATES:
                    holder = next((c for c in value.named_children if c.type == 'argument_list'), None)
                    if holder is not None and all(
                            a.type in ('identifier', 'integer_literal', 'string_literal', 'null_literal',
                                       'boolean_literal') or (a.type == 'argument' and a.named_children
                            and a.named_children[-1].type in ('identifier', 'integer_literal', 'string_literal',
                                                              'null_literal', 'boolean_literal'))
                            for a in holder.named_children):
                        continue  # a thing made only from the arguments
                return True
            if step.type == 'assignment_expression':
                right = step.child_by_field_name('right')
                if right is not None and right.type in ('method_invocation', 'invocation_expression') \
                        and Call(right).name in step_names:
                    continue  # keeping the step's answer
                return True
            return True  # an if, a loop, a try, a throw, anything else is its own work
        return False

    def implementation(self, child, step, types):
        """The body kind of `step` as the child writes it, or None when it does not write it."""
        for name in [child] + types.above(child):
            info = self.classes.get(name)
            if info is None:
                continue
            body = info['methods'].get(step)
            if body is not None:
                return body if body != 'abstract' else None
        return None

    def join(self, signs, types, records):
        for parent, methods in self.templates.items():
            if parent not in types.all or types.all[parent]['kind'] != 'abstract':
                continue
            best = None
            for method, info in methods.items():
                if not info['all_on_itself']:
                    continue
                work_steps, parts = [], []
                for step, line in sorted({c[0]: min(l for s, l in info['calls'] if s == c[0])
                                          for c in info['calls']}.items()):
                    impls = [child for child in types.below(parent)
                             if (body := self.implementation(child, step, types)) is not None]
                    bodies = [self.implementation(child, step, types) for child in impls]
                    if sum(1 for b in bodies if b == 'other') >= 2:
                        work_steps.append((step, line, impls))
                if len(work_steps) >= 2 or (len(work_steps) == 1 and info['own']):
                    score = (len(work_steps), -min(line for _, line, _ in work_steps))
                    if best is None or score > best[0]:
                        best = (score, method, work_steps[0][1], work_steps[0][2])
            if best is not None:
                _, method, line, parts = best
                add(types.all[parent], 'template_method', parent + '::' + method,
                    types.all[parent]['file'], line, parts + [parent])

SIGN = TemplateMethodSign
