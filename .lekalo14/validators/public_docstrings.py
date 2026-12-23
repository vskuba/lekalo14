"""Every public function has a docstring that says why it exists."""

import ast

BAD = "def public():\n    pass\n"


def public_docstrings(file):
    """A reader finds the reason above a function, not in a comment."""
    tree = ast.parse(file.anywhere)
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and not node.name.startswith("_") and ast.get_docstring(node) is None:
            return f"a docstring for {node.name} on line {node.lineno}"
    return True
