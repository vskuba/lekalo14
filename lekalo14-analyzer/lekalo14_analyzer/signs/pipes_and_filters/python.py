"""Pipes and Filters: the filters stand in a list, and a loop hands the answer of one to the next: x = step(x);
or three or more functions one after another take the same data and give it back."""
import ast

from ...sign_groups import add
from ...signs_py import own_property


def filters(body, own):
    """{name: functions one after another take what it holds and give it back}: data = f(data), then data = g(h(data)).

    Only steps that follow each other count: the same list of statements, or an `if` without `else`, a step that may be left
    out. Steps in different ways of a condition are a choice. f(data) alone changes the data in its place.
    """
    kept, changed = {}, {}

    def through(call, name):
        """The functions of the call from the inside out, when they take the name."""
        while isinstance(call, ast.Call):
            given = call.args + [one.value for one in call.keywords]
            inner = [one for one in given if isinstance(one, ast.Call) and through(one, name)]
            if not own(call) or not (inner or any(isinstance(one, ast.Name) and one.id == name for one in given)):
                return []
            return (through(inner[0], name) if inner else []) + [own(call)]
        return []

    def read(steps):
        for one in steps:
            if isinstance(one, ast.If) and not one.orelse and not isinstance(one.body[-1], (ast.Return, ast.Continue, ast.Break, ast.Raise)):
                read(one.body)
            elif isinstance(one, ast.Assign):
                for target in one.targets:
                    for name in target.elts if isinstance(target, ast.Tuple) else [target]:
                        if isinstance(name, ast.Name):
                            kept.setdefault(name.id, []).extend(through(one.value, name.id))
            elif isinstance(one, ast.Expr) and isinstance(one.value, ast.Call) and one.value.args and isinstance(one.value.args[0], ast.Name):
                changed.setdefault(one.value.args[0].id, []).extend([own(one.value)] if own(one.value) else [])

    read(body)
    return {name: list(dict.fromkeys(steps + changed.get(name, []))) for name, steps in kept.items() if len(set(steps)) >= 2}


def handed_on(loop):
    """Whether the loop calls its own part with a name and keeps the answer in the same name."""
    if not isinstance(loop, (ast.For, ast.AsyncFor)) or not isinstance(loop.target, ast.Name):
        return False
    for one in ast.walk(loop):
        if not isinstance(one, ast.Assign):
            continue
        call = one.value.value if isinstance(one.value, ast.Await) else one.value
        if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name) or call.func.id != loop.target.id:
            continue
        given = {arg.id for arg in call.args + [key.value for key in call.keywords] if isinstance(arg, ast.Name)}
        kept = {name.id for target in one.targets
                for name in (target.elts if isinstance(target, ast.Tuple) else [target]) if isinstance(name, ast.Name)}
        if given & kept:
            return True
    return False


def names_in(source, near, full):
    """The full names a list is made of; a name may be a function or another list, `join` tells them apart.

    `near` holds the lists of the function and of its object, `full(node)` gives the full name of a name in the code.
    """
    if isinstance(source, (ast.List, ast.Tuple)):
        return [name for one in source.elts for name in names_in(one, {}, full)]
    if isinstance(source, ast.BinOp) and isinstance(source.op, ast.Add):
        return names_in(source.left, near, full) + names_in(source.right, near, full)
    if isinstance(source, ast.Subscript) and isinstance(source.slice, ast.Slice):
        return names_in(source.value, near, full)
    if isinstance(source, ast.Call) and getattr(source.func, 'id', '') in ('list', 'reversed', 'tuple') and source.args:
        return names_in(source.args[0], near, full)
    if isinstance(source, (ast.Name, ast.Attribute)):
        name = ast.unparse(source)
        return near[name] if name in near else [full(source)]
    return []


def lists_of(body, full):
    """{name or self.name: what its list is made of} of the assignments in the code."""
    return {ast.unparse(target): names_in(one.value, {}, full)
            for part in body for one in ast.walk(part) if isinstance(one, (ast.Assign, ast.AnnAssign))
            and isinstance(one.value, (ast.List, ast.Tuple))
            for target in (one.targets if isinstance(one, ast.Assign) else [one.target])}


class Sign:
    """The Pipes and Filters sign of Python."""

    def __init__(self):
        self.lists = {}  # full name of a list -> the functions in it
        self.loops = []  # (names of the filters or of their lists, function, file, line)
        self.sequential = []  # (file, line, function, its filters)

    def read(self, reader, tree, module, rel, resolver):
        home = module + '.' if module else ''
        whole = [one for one in tree.body if isinstance(one, (ast.Assign, ast.AnnAssign))]
        for name, parts in lists_of(whole, resolver.resolve_dotted).items():
            self.lists[home + name] = parts
        self.read_functions(tree.body, module, {}, rel, resolver)
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                fields = lists_of(node.body, resolver.resolve_dotted)
                for one in node.body:  # a list in the body of the class is a field of its objects
                    if isinstance(one, (ast.Assign, ast.AnnAssign)):
                        fields.update({'self.' + name: parts for name, parts in lists_of([one], resolver.resolve_dotted).items()})
                kept = {name: parts for name, parts in fields.items() if name.startswith('self.')}
                self.read_functions(node.body, module + '.' + node.name if module else node.name, kept, rel, resolver)

    def read_functions(self, body, home, kept, rel, resolver):
        functions = [one for one in body if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))]
        names = {one.name for one in functions}

        def own(call):
            called = call.func if isinstance(call, ast.Call) else None
            name = called.id if isinstance(called, ast.Name) else own_property(called)
            return (home + '.' + name if home else name) if name in names else None

        def called(call):
            # a filter may live in another file, a rule of the same family stands beside
            return own(call) or (resolver.resolve_dotted(call.func) if isinstance(call.func, (ast.Name, ast.Attribute)) else None)

        for function in functions:
            for steps in filters(function.body, called).values():
                self.sequential.append((rel, function.lineno, home + '.' + function.name if home else function.name, steps))
            near = {**kept, **lists_of(function.body, resolver.resolve_dotted)}
            for loop in ast.walk(function):
                if handed_on(loop):
                    parts = names_in(loop.iter, near, resolver.resolve_dotted)
                    self.loops.append((parts, home + '.' + function.name if home else function.name, rel, loop.lineno))

    def join(self, records, types):
        known = {one['name'] for one in records if one['kind'] != 'module'}
        known |= {one['name'] + '.' + name if one['name'] else name
                  for one in records if one['kind'] == 'module' for name in one['methods']}
        homes = {one['file']: one for one in reversed(records)}
        for rel, line, name, steps in self.sequential:
            parts = {one for one in steps if one in known and one != name}
            if len(parts) >= 3 and rel in homes:
                add(homes[rel], 'pipes_and_filters', name, rel, line, parts)
        module_known = {one['name'] + '.' + name if one['name'] else name
                        for one in records if one['kind'] == 'module' for name in one['methods']}
        seen = set()
        for names, name, rel, line in self.loops:
            parts = {part for one in names for part in self.lists.get(one, [one])} & module_known
            if len(parts) >= 3 and rel in homes and (rel, frozenset(parts)) not in seen:
                seen.add((rel, frozenset(parts)))
                add(homes[rel], 'pipes_and_filters', name, rel, line, parts)


SIGN = Sign
