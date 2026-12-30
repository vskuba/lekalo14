"""Strategy: a table of three or more functions or classes, one is taken by key and called: TABLE[key](…)."""
import ast

from ...sign_groups import add
from ...signs_py import FUNCTIONS, params_of


def taken_by_key(node):
    """(table, what is taken when the key is not there) of TABLE[key](…) and TABLE.get(key, other)(…), else None."""
    taken = node.func if isinstance(node, ast.Call) else None
    if isinstance(taken, ast.Subscript):
        table, key, other = taken.value, taken.slice, None
    elif isinstance(taken, ast.Call) and isinstance(taken.func, ast.Attribute) and taken.func.attr == 'get' and taken.args:
        table, key, other = taken.func.value, taken.args[0], taken.args[1] if len(taken.args) > 1 else None
    else:
        return None
    if isinstance(key, ast.Constant) or not isinstance(table, (ast.Name, ast.Attribute)):
        return None  # a fixed key chooses nothing
    return table, other


def full_name(node, resolver):
    return resolver.resolve_dotted(node) if isinstance(node, (ast.Name, ast.Attribute)) else None


class Sign:
    """The Strategy sign of Python."""

    def __init__(self):
        self.tables = {}  # table -> the functions and classes in it, None for a lambda
        self.choices = {}  # table -> (file, line) that takes a part by key and calls it
        self.others = {}  # table -> the parts taken when the key is not in the table
        self.choosers = {}  # function -> {the parameters whose part it takes by key and calls: their places}
        self.handed = []  # (function, place or name of the parameter, table, file, line)

    def read(self, reader, tree, module, rel, resolver):
        home = module + '.' if module else ''
        for node in tree.body:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
            if targets and isinstance(node.value, ast.Dict) and node.value.values:
                parts = [None if isinstance(one, ast.Lambda) else full_name(one, resolver) or '' for one in node.value.values]
                for target in targets:
                    if isinstance(target, ast.Name):
                        self.tables[home + target.id] = parts
            if isinstance(node, FUNCTIONS):
                params = params_of(node)
                chosen = {taken[0].id for taken in map(taken_by_key, ast.walk(node)) if taken and isinstance(taken[0], ast.Name)}
                self.choosers[home + node.name] = {name: at for at, name in enumerate(params) if name in chosen}
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            taken = taken_by_key(node)
            if taken:
                table = full_name(taken[0], resolver)
                if table:
                    self.choices.setdefault(table, (rel, node.lineno))
                    self.others.setdefault(table, set()).add(full_name(taken[1], resolver))
                continue
            called = full_name(node.func, resolver)
            if called:
                for at, one in [*enumerate(node.args), *((key.arg, key.value) for key in node.keywords)]:
                    table = full_name(one, resolver)
                    if table:
                        self.handed.append((called, at, table, rel, node.lineno))

    def join(self, records, types):
        known = {one['name'] for one in records if one['kind'] != 'module'}
        known |= {one['name'] + '.' + fn if one['name'] else fn for one in records if one['kind'] == 'module' for fn in one['methods']}
        homes = {one['file']: one for one in reversed(records)}
        for called, at, table, rel, line in self.handed:
            chosen = self.choosers.get(called, {})
            if table in self.tables and (at in chosen or at in chosen.values()):
                self.choices.setdefault(table, (rel, line))
        for table, (rel, line) in sorted(self.choices.items()):
            parts = {one for one in self.tables.get(table, ()) if one is not None}
            if parts and parts <= known and rel in homes:
                parts |= self.others.get(table, set()) & known
                if len(parts) >= 3:
                    add(homes[rel], 'strategy', table, rel, line, parts)


SIGN = Sign
