"""One statement on a line, and no body behind the colon."""

import ast

BAD = "x = 1; y = 2\n"


def one_statement(file):
    """Nobody reads two statements on one line."""
    tree = ast.parse(file.anywhere)
    for node in ast.walk(tree):
        bodies = []
        for name in ("body", "orelse", "finalbody"):
            value = getattr(node, name, None)
            if isinstance(value, list):
                bodies.append(value)
        for body in bodies:
            lines = [item.lineno for item in body if isinstance(item, ast.stmt)]
            if len(lines) != len(set(lines)):
                return f"two statements on line {_first_duplicate(lines)}"
            if isinstance(node, ast.stmt) and body and lines \
                    and lines[0] == node.lineno and not isinstance(node, ast.Expr):
                return f"a body behind the colon on line {node.lineno}"
    return True


def _first_duplicate(lines):
    seen = set()
    for line in lines:
        if line in seen:
            return line
        seen.add(line)
    return lines[0]
