"""Walking Python files for the proofs: the names and files they share."""
import ast
import os

SKIP_DIRS = {'.git', '.venv', '__pycache__', 'build', 'node_modules', 'tests'}


def dotted(node):
    """The dotted name of an attribute chain, or None if it does not end in a name."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return list(reversed(parts))
    return None


def last(node):
    """The last part of a name node, or None for other nodes."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def files_of(root, dirs):
    """The Python files under the given dirs, skipping tests and tool folders."""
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
