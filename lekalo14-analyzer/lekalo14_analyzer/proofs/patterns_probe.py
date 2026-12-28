#!/usr/bin/env python3
"""Structural design-pattern candidates, decided by ast alone (proposals, not facts).

Usage: patterns9.py ROOT DIR [DIR ...]  ->  pattern file:line (one per line).
"""
import ast
import os
import sys

try:
    from .walk import dotted, last, files_of
except ImportError:
    from walk import dotted, last, files_of


def all_functions(tree):
    """Every function definition in the tree, in walk order."""
    for child in ast.walk(tree):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield child


def call_chain_depth(node):
    """Calls nested in the first argument: a(b(c(x))) has depth 3."""
    depth = 0
    while isinstance(node, ast.Call):
        depth += 1
        node = node.args[0] if node.args else None
    return depth


def calls_itself(fn, nodes):
    """Whether any node calls the function by name, or through self or cls."""
    return any(isinstance(n, ast.Call) and (
        (isinstance(n.func, ast.Name) and n.func.id == fn.name)
        or (isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name)
            and n.func.value.id in ('self', 'cls') and n.func.attr == fn.name))
        for n in nodes)


def branches_on_type(nodes):
    """Whether any node branches on isinstance or type."""
    return any(isinstance(n, ast.Call) and last(n.func) in ('isinstance', 'type')
               or (isinstance(n, ast.IfExp) and isinstance(n.test, ast.Call)
                   and last(n.test.func) in ('isinstance', 'type'))
               for n in nodes)


def branches_on_first_arg(fn, nodes):
    """Whether any node looks up a subscript by the first argument of the function."""
    return any(isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name)
               and n.value.id in {a.arg for a in fn.args.args[:1]}
               for n in nodes)


def visitor_hits(tree, rel):
    """Interpreter and visitor hits: recursive branching, walk dispatch, NodeVisitor."""
    out = []
    for fn in all_functions(tree):
        body_text = list(ast.walk(fn))
        recursive = calls_itself(fn, body_text)
        if recursive and (branches_on_type(body_text) or branches_on_first_arg(fn, body_text)):
            out.append(('interpreter', rel, fn.lineno))
        walk_dispatch = any(isinstance(n, ast.Call) and last(n.func) in ('walk', 'iter_child_nodes')
                            and recursive for n in body_text)
        if walk_dispatch:
            out.append(('visitor', rel, fn.lineno))
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            if any(last(b) == 'NodeVisitor' for b in node.bases):
                out.append(('visitor', rel, node.lineno))
    return out


def strategy_tables(tree):
    """Module-level tables of functions, by name, with their line numbers."""
    tables = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, (ast.Dict, ast.Tuple, ast.List)):
            values = node.value.values if isinstance(node.value, ast.Dict) else node.value.elts
            if values and all(isinstance(v, (ast.Name, ast.Lambda, ast.Attribute)) for v in values):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        tables[target.id] = node.lineno
    return tables


def find_strategy(tree, rel):
    """Strategy hits: calls through a subscript of a table of functions."""
    tables = strategy_tables(tree)
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Subscript) \
                and isinstance(node.func.value, ast.Name) and node.func.value.id in tables:
            out.append(('strategy', rel, node.lineno))
    return out


def find_pipes(tree, rel):
    """Pipes hits: one value through three or more calls in a row."""
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and call_chain_depth(node) >= 3:
            out.append(('pipes', rel, node.lineno))
    return out


def registry_names(tree):
    """Module-level dict, list or set assignments, by name, with their line numbers."""
    registries = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, (ast.Dict, ast.List, ast.Set)):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    registries[target.id] = node.lineno
    return registries


def registry_access(fn, name):
    """Whether a function writes and reads a registry by subscript or by a method call."""
    written = read = False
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
    return written, read


def find_registries(tree, rel):
    """Registry hits: a module-level collection written and read by functions."""
    out = []
    for name, line in registry_names(tree).items():
        written = read = False
        for fn in all_functions(tree):
            fn_written, fn_read = registry_access(fn, name)
            written = written or fn_written
            read = read or fn_read
        if written and read:
            out.append(('registry', rel, line))
    return out


def find_template_methods(tree, rel):
    """Template method hits: a function taking a callable parameter it calls between steps."""
    out = []
    for fn in all_functions(tree):
        params = {a.arg for a in fn.args.args + fn.args.kwonlyargs}
        called_params = {n.func.id for n in ast.walk(fn)
                         if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                         and n.func.id in params}
        if called_params and len(fn.body) >= 3:
            out.append(('template_method', rel, fn.lineno))
    return out


def find_facade(tree, rel):
    """Facade hits: a thin module calling three or more other modules, defining no class."""
    top_funcs = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    if len(top_funcs) < 3 or any(isinstance(n, ast.ClassDef) for n in tree.body):
        return []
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
        return [('facade', rel, 1)]
    return []


def scan_tree(tree, rel):
    """All pattern hits of a tree, in the order the checks find them."""
    out = []
    out.extend(visitor_hits(tree, rel))
    out.extend(find_strategy(tree, rel))
    out.extend(find_pipes(tree, rel))
    out.extend(find_registries(tree, rel))
    out.extend(find_template_methods(tree, rel))
    out.extend(find_facade(tree, rel))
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
