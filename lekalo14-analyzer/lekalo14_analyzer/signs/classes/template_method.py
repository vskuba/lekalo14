"""Template method for Java and C#: a ready method of an abstract parent calls on itself a
method abstract in the parent, and two or more children of the project write that step."""
from ...sign_groups import add
from ...trees.class_signs import (CREATES, Call, bare, function_name, is_abstract_function,
                                  marks, return_type, return_values, steps_of, walk)
from ...trees.nodes import base, text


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
            for node in walk(function):
                if node.type in ('method_invocation', 'invocation_expression'):
                    call = Call(node)
                    if call.on_itself and call.name in abstract:
                        self.templates.setdefault(one.name, {}).setdefault(name, []).append(
                            (call.name, node.start_point.row + 1))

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
        if not any(one.type == 'return_statement' and one.named_children for one in steps):
            return 'other'
        if self.returns_new(function, funcs, seen):
            return 'new'
        return 'other'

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
            for method, calls in methods.items():
                if best is None or len(calls) > len(best[1]) or (len(calls) == len(best[1])
                                                                and min(line for _, line in calls) < min(line for _, line in best[1])):
                    best = (method, calls)
            if best is None:
                continue
            method, calls = best
            step, line = min(calls, key=lambda one: one[1])
            parts, bodies = [], []
            for child in types.below(parent):
                body = self.implementation(child, step, types)
                if body is not None:
                    parts.append(child)
                    bodies.append(body)
            if len(parts) < 2:
                continue
            non_empty = [b for b in bodies if b != 'empty']
            if not non_empty:
                continue
            if all(b in ('new', 'factory') for b in non_empty):
                continue  # the step only gives back a new object: factory method
            if all(b == 'literal' for b in non_empty):
                continue  # the step only gives back a constant
            add(types.all[parent], 'template_method', parent + '::' + method,
                types.all[parent]['file'], line, parts + [parent])


SIGN = TemplateMethodSign
