"""Pipes and Filters: the filters stand in a list, and a loop hands the answer of one to the next: x = step(x)."""
import ast

from ...sign_groups import add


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
    """The sign of a list of filters in Python; filters called one after another by name are read in signs_py."""

    def __init__(self):
        self.lists = {}  # full name of a list -> the functions in it
        self.loops = []  # (names of the filters or of their lists, function, file, line)

    def read(self, reader, tree, module, rel, resolver):
        home = module + '.' if module else ''
        whole = [one for one in tree.body if isinstance(one, (ast.Assign, ast.AnnAssign))]
        for name, parts in lists_of(whole, resolver.resolve_dotted).items():
            self.lists[home + name] = parts
        self.read_functions(tree.body, home, {}, rel, resolver)
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                fields = lists_of(node.body, resolver.resolve_dotted)
                for one in node.body:  # a list in the body of the class is a field of its objects
                    if isinstance(one, (ast.Assign, ast.AnnAssign)):
                        fields.update({'self.' + name: parts for name, parts in lists_of([one], resolver.resolve_dotted).items()})
                kept = {name: parts for name, parts in fields.items() if name.startswith('self.')}
                self.read_functions(node.body, home + node.name + '.', kept, rel, resolver)

    def read_functions(self, body, home, kept, rel, resolver):
        for function in body:
            if isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
                near = {**kept, **lists_of(function.body, resolver.resolve_dotted)}
                for loop in ast.walk(function):
                    if handed_on(loop):
                        parts = names_in(loop.iter, near, resolver.resolve_dotted)
                        self.loops.append((parts, home + function.name, rel, loop.lineno))

    def join(self, records, types):
        known = {one['name'] + '.' + name if one['name'] else name
                 for one in records if one['kind'] == 'module' for name in one['methods']}
        homes = {one['file']: one for one in reversed(records)}
        seen = set()
        for names, name, rel, line in self.loops:
            parts = {part for one in names for part in self.lists.get(one, [one])} & known
            if len(parts) >= 3 and rel in homes and (rel, frozenset(parts)) not in seen:
                seen.add((rel, frozenset(parts)))
                add(homes[rel], 'pipes_and_filters', name, rel, line, parts)


SIGN = Sign
