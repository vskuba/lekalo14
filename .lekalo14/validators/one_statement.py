"""One statement on a line, and no body behind the colon."""

import ast

BAD = "x = 1; y = 2\n"


def one_statement(file):
    """Nobody reads two statements on one line."""
    lines = file.anywhere.splitlines()
    for node in ast.walk(ast.parse(file.anywhere)):
        if not isinstance(node, ast.stmt):
            continue
        before = lines[node.lineno - 1].encode()[:node.col_offset].strip()
        if before.endswith(b";"):
            return f"two statements on line {node.lineno}"
        if before:
            return f"a body behind the colon on line {node.lineno}"
    return True
