"""Specification: many rules of one kind in one file, their answers go into one list."""
import ast
import re

from ...signs_py import own_property


def collected(function, own):
    """{list: names of the functions whose answers go into it}: list.extend(f(…)), list += f(…), [*f(…), *g(…)], f(…) + g(…).

    list.append(f(…)) is another thing: a rule may find nothing or a lot, a row of a report is always one.

    `own(call)` gives the full name of the called function, or None. An answer may wait in a variable first.
    """
    given = {}
    for node in ast.walk(function):
        if isinstance(node, ast.Assign) and own(node.value):
            for target in node.targets:
                for one in target.elts if isinstance(target, ast.Tuple) else [target]:
                    if isinstance(one, ast.Name):
                        given.setdefault(one.id, set()).add(own(node.value))
    lists = {}

    def put(name, node):
        node = node.value if isinstance(node, ast.Starred) else node
        lists.setdefault(name, set()).update({own(node)} - {None} or (given.get(node.id, set()) if isinstance(node, ast.Name) else set()))

    for node in ast.walk(function):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ('extend', 'update')
                and isinstance(node.func.value, ast.Name) and node.args):
            put(node.func.value.id, node.args[0])
        elif isinstance(node, ast.AugAssign) and isinstance(node.op, (ast.Add, ast.BitOr)) and isinstance(node.target, ast.Name):
            put(node.target.id, node.value)
        elif isinstance(node, ast.List):
            for one in node.elts:
                if isinstance(one, ast.Starred):
                    put(node.lineno, one)
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            for one in (node.left, node.right):
                put('+', one)
    return lists


# how a rule is named: its answer is what is wrong with a thing. Functions that only gather data end with other words
VERDICTS = {'error', 'fault', 'problem', 'violation', 'issue', 'warning', 'finding', 'mistake', 'conflict', 'defect', 'loss', 'check', 'rule'}


def last_word(name):
    """_debt_losses and _move_loss are brothers: the last word of the name without its plural."""
    word = name.rsplit('.', 1)[-1].lower().rstrip('_').rsplit('_', 1)[-1]
    return re.sub(r'(ss|x|ch|sh)es$|(?<!s)s$', r'\1', word)


class Sign:
    """The Specification sign of Python."""

    def __init__(self):
        self.rules = {}  # (file, last word) -> {function that collects: (line, functions whose answers it collects)}

    def read(self, reader, tree, module, rel, resolver):
        self.read_functions(tree.body, module, rel, resolver)
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                self.read_functions(node.body, module + '.' + node.name if module else node.name, rel, resolver)

    def read_functions(self, body, home, rel, resolver):
        """What a function does with the answers of others: collects rules of one kind into one list."""
        functions = [one for one in body if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef))]
        names = {one.name for one in functions}

        def own(call):
            called = call.func if isinstance(call, ast.Call) else None
            name = called.id if isinstance(called, ast.Name) else own_property(called)
            return (home + '.' + name if home else name) if name in names else None

        for one in functions:
            for found in collected(one, own).values():
                for word in {last_word(name) for name in found} & VERDICTS:
                    same = {name for name in found if last_word(name) == word}
                    if len(same) >= 3:
                        name = home + '.' + one.name if home else one.name
                        line, known = self.rules.setdefault((rel, word), {}).get(name, (one.lineno, set()))
                        self.rules[rel, word][name] = (line, known | same)

    def join(self, records, types):
        for (rel, _), rows in sorted(self.rules.items()):
            # one rule may collect others, then it is no rule itself; four are a family, three may meet by chance
            parts = {one for _, same in rows.values() for one in same} - set(rows)
            home = next((one for one in records if one['file'] == rel), None)
            if len(parts) >= 4 and home is not None:
                name, (line, _) = max(rows.items(), key=lambda row: (len(row[1][1]), row[0]))
                home.setdefault('groups', []).append({'kind': 'specification', 'name': name, 'file': rel, 'line': line, 'parts': sorted(parts)})


SIGN = Sign
