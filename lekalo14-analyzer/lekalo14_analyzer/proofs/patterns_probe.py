#!/usr/bin/env python3
"""Structural design-pattern candidates, decided by ast alone (proposals, not facts).

Usage: patterns9.py ROOT DIR [DIR ...]  ->  pattern file:line (one per line).
"""
import ast
import os
import sys

SKIP_DIRS = {'.git', '.venv', '__pycache__', 'build', 'node_modules', 'tests'}


def dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return list(reversed(parts))
    return None


def last(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def files_of(root, dirs):
    found = []
    for one in dirs:
        base = os.path.join(root, one)
        if os.path.isfile(base):
            if base.endswith('.py'):
                found.append(base)
            continue
        for current, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            for name in sorted(filenames):
                if name.endswith('.py') and not name.startswith('test_') and not name.endswith('_test.py') \
                        and name != 'conftest.py':
                    found.append(os.path.join(current, name))
    return found


def call_chain_depth(node):
    """Calls nested in the first argument: a(b(c(x))) has depth 3."""
    depth = 0
    while isinstance(node, ast.Call):
        depth += 1
        node = node.args[0] if node.args else None
    return depth


def scan_tree(tree, rel):
    out = []

    def functions(node):
        for child in ast.walk(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                yield child

    # Interpreter: recursive function branching on the type or a key of a node.
    # Visitor: a NodeVisitor subclass, or a walk with ast.walk/iter_child_nodes.
    for fn in functions(tree):
        body_text = list(ast.walk(fn))
        recursive = any(isinstance(n, ast.Call) and (
            (isinstance(n.func, ast.Name) and n.func.id == fn.name)
            or (isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name)
                and n.func.value.id in ('self', 'cls') and n.func.attr == fn.name))
            for n in body_text)
        type_branch = any(isinstance(n, ast.Call) and last(n.func) in ('isinstance', 'type')
                          or (isinstance(n, ast.IfExp) and isinstance(n.test, ast.Call)
                              and last(n.test.func) in ('isinstance', 'type'))
                          for n in body_text)
        key_branch = any(isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name)
                         and n.value.id in {a.arg for a in fn.args.args[:1]}
                         for n in body_text)
        if recursive and (type_branch or key_branch):
            out.append(('interpreter', rel, fn.lineno))
        walk_dispatch = any(isinstance(n, ast.Call) and last(n.func) in ('walk', 'iter_child_nodes')
                            and recursive for n in body_text)
        if walk_dispatch:
            out.append(('visitor', rel, fn.lineno))
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            if any(last(b) == 'NodeVisitor' for b in node.bases):
                out.append(('visitor', rel, node.lineno))

    # Strategy: a table mapping keys to functions, called through the lookup.
    tables = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, (ast.Dict, ast.Tuple, ast.List)):
            values = node.value.values if isinstance(node.value, ast.Dict) else node.value.elts
            if values and all(isinstance(v, (ast.Name, ast.Lambda, ast.Attribute)) for v in values):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        tables[target.id] = node.lineno
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Subscript) \
                and isinstance(node.func.value, ast.Name) and node.func.value.id in tables:
            out.append(('strategy', rel, node.lineno))

    # Pipes and filters: one value through three or more calls in a row.
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and call_chain_depth(node) >= 3:
            if not isinstance(node.func, ast.Call) or call_chain_depth(node.func) >= 3:
                pass
            out.append(('pipes', rel, node.lineno))
    # de-duplicate nested chain reports: keep only outermost (func is Call of depth>=3 handled by walk order? keep all, sort later)

    # Registry: a module-level dict/list written and read by functions.
    registries = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, (ast.Dict, ast.List, ast.Set)):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    registries[target.id] = node.lineno
    for name in registries:
        written = read = False
        for fn in functions(tree):
            for n in ast.walk(fn):
                if isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name) and n.value.id == name:
                    if isinstance(n.ctx, ast.Store):
                        written = True
                    elif isinstance(n.ctx, ast.Load):
                        read = True
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) \
                        and n.func.attr in ('get', 'setdefault', 'update') \
                        and isinstance(n.func.value, ast.Name) and n.func.value.id == name:
                    read = True
        if written and read:
            out.append(('registry', rel, registries[name]))

    # Template method: a function taking a callable parameter it calls between steps.
    for fn in functions(tree):
        params = {a.arg for a in fn.args.args + fn.args.kwonlyargs}
        called_params = {n.func.id for n in ast.walk(fn)
                         if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                         and n.func.id in params}
        if called_params and len(fn.body) >= 3:
            out.append(('template_method', rel, fn.lineno))

    # Facade: a thin module calling three or more other modules, defining no class.
    top_funcs = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    if len(top_funcs) >= 3 and not any(isinstance(n, ast.ClassDef) for n in tree.body):
        called_roots = set()
        thin = True
        for fn in top_funcs:
            if fn.end_lineno - fn.lineno + 1 > 20:
                thin = False
                break
            for n in ast.walk(fn):
                if isinstance(n, ast.Call):
                    parts = dotted(n.func)
                    if parts and parts[0] not in ('self', 'cls') and len(parts) >= 2:
                        called_roots.add(parts[0])
                    elif isinstance(n.func, ast.Name) and n.func.id in ('print', 'len', 'str', 'int'):
                        pass
        if thin and len(called_roots) >= 3:
            out.append(('facade', rel, 1))
    return out


def main(argv):
    root, dirs = argv[1], argv[2:]
    for path in files_of(root, dirs):
        try:
            with open(path, encoding='utf-8') as fh:
                tree = ast.parse(fh.read(), filename=path)
        except (OSError, SyntaxError):
            continue
        rel = os.path.relpath(path, root).replace(os.sep, '/')
        for kind, rel_, line in scan_tree(tree, rel):
            print(f'{kind}\t{rel_}:{line}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
