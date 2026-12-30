"""Pipes and filters: the same data goes through three or more functions of the project, one after another.

A chain of assignments `data = f(data)`, `data = g(data)` or a chain of `.map(|s| f(s))` calls names the steps.
The owner is the function that runs the chain; two filters, or the same filter twice, are no pipe.
"""
from ...trees.rust_signs import add, base, call_on, closure_params, text, walk


class PipesAndFiltersSign:
    def __init__(self):
        self.rows = []  # (home record, owner, file, line, parts)

    def read(self, signs, source):
        for src, space, function, record in signs.functions:
            if src is not source:
                continue
            body = function.child_by_field_name('body')
            if body is None:
                continue
            home = signs.home_record(src, record)
            if home is None:
                continue
            own = signs.fn_full(src, function, record)
            for steps in self.assignment_chains(signs, body, src, space).values():
                parts = {step for step in steps if step and step != own}
                if len(parts) >= 3:
                    self.rows.append((home, own, src.rel, body.start_point.row + 1, parts))
                    break
            else:
                parts = {signs.resolve_fn(step, src, space) for step in self.map_chain(body)} - {None, own}
                if len(parts) >= 3:
                    self.rows.append((home, own, src.rel, body.start_point.row + 1, parts))

    def join(self, signs, records):
        for home, own, rel, line, parts in self.rows:
            add(home, 'pipes_and_filters', own, rel, line, parts)

    def assignment_chains(self, signs, body, source, space):
        """{variable: [functions]} of `data = f(data)`, then `data = g(data)`, in the order they appear."""
        chains = {}

        def through(call, var):
            if call is None or call.type != 'call_expression':
                return []
            args = call.child_by_field_name('arguments').named_children if call.child_by_field_name('arguments') else []
            inner = [one for one in args if one.type == 'call_expression' and through(one, var)]
            if not (inner or any(one.type == 'identifier' and text(one) == var for one in args)):
                return []
            return (through(inner[0], var) if inner else []) + [call]

        for one in walk(body):
            target, value = None, None
            if one.type == 'assignment_expression':
                target = one.child_by_field_name('left')
                value = one.child_by_field_name('right')
            elif one.type == 'let_declaration':
                pattern = one.child_by_field_name('pattern')
                if pattern is not None and pattern.type == 'identifier':
                    target, value = pattern, one.child_by_field_name('value')
            if target is None or target.type != 'identifier' or value is None or value.type != 'call_expression':
                continue
            for step in through(value, text(target)):
                function = step.child_by_field_name('function')
                if function.type in ('identifier', 'scoped_identifier'):
                    chains.setdefault(text(target), []).append(signs.resolve_fn(base(function), source, space))
        return {var: list(dict.fromkeys(steps)) for var, steps in chains.items() if len(set(steps)) >= 2}

    def map_chain(self, body):
        """Function names of `.map(|s| f(s)).map(|s| g(s))...`, from the innermost outward."""
        found = []
        for one in walk(body):
            if one.type != 'call_expression' or not call_on(one, 'map'):
                continue
            chain, current = [], one
            while current is not None and current.type == 'call_expression' and call_on(current, 'map'):
                args = current.child_by_field_name('arguments').named_children
                if args and args[0].type == 'closure_expression':
                    body_of = args[0].child_by_field_name('body')
                    if body_of is not None and body_of.type == 'call_expression' \
                            and body_of.child_by_field_name('function').type == 'identifier' \
                            and body_of.child_by_field_name('arguments').named_children \
                            and body_of.child_by_field_name('arguments').named_children[0].type == 'identifier' \
                            and text(body_of.child_by_field_name('arguments').named_children[0]) in closure_params(args[0]):
                        chain.append(text(body_of.child_by_field_name('function')))
                current = current.child_by_field_name('function').child_by_field_name('value')
            found.extend(reversed(chain))
        return found


SIGN = PipesAndFiltersSign
