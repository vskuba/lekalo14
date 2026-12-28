"""The BAD samples of a validator, read from its source without running it."""
from __future__ import annotations

import ast
from pathlib import Path

from .base import BAD_EMPTY, BAD_LITERAL, BAD_PATHS


def bad_literal(text: str) -> tuple[list[tuple[dict, list[tuple[str, str]]]] | None, str | None, int]:
    """Read the BAD literal from validator source without running the file."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return None, BAD_LITERAL, 1
    return _bad_from_tree(tree)


def _bad_path(value: object) -> bool:
    """A sample path is a relative text path that stays inside its sample root."""
    if not isinstance(value, str) or not value or value.startswith("/"):
        return False
    return ".." not in Path(value).parts


def _bad_mapping(value: dict) -> list[tuple[str, str]] | None:
    """One BAD mapping as (path, text) pairs: only the first file must have a text."""
    if not value:
        return None
    items = list(value.items())
    for index, (key, item) in enumerate(items):
        if not _bad_path(key) or not isinstance(item, str):
            return None
        if index == 0 and not item:
            return None
    return [(str(key), str(item)) for key, item in items]


def _bad_settings(value: object) -> dict | None:
    """One BAD sample's settings: a mapping of texts, or None when one is wrong."""
    if not isinstance(value, dict):
        return None
    settings = {}
    for key, item in value.items():
        if not isinstance(key, str) or not key or not isinstance(item, str) or not item:
            return None
        settings[key] = item
    return settings


def _bad_sample(value: object):
    """One BAD sample as (settings, (path, text) pairs), or None when it is wrong."""
    if isinstance(value, str):
        return ({}, [("sample.txt", value)]) if value else None
    if isinstance(value, dict):
        sample = _bad_mapping(value)
        return ({}, sample) if sample is not None else None
    if isinstance(value, tuple) and len(value) == 2:
        settings = _bad_settings(value[0])
        if settings is None:
            return None
        sample = _bad_sample(value[1])
        if sample is None or sample[0]:
            return None
        return settings, sample[1]
    return None


def _literal_value(node: ast.AST):
    """A literal from the tree: texts, whole numbers, lists, tuples, dicts, texts built by + and *."""
    if isinstance(node, ast.Constant) and isinstance(node.value, (str, int)) \
            and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _literal_value(node.left), _literal_value(node.right)
        if type(left) is str and type(right) is str:
            return left + right
        raise ValueError("BAD adds texts only")
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
        left, right = _literal_value(node.left), _literal_value(node.right)
        if type(left) is str and type(right) is int and right >= 0:
            return left * right
        if type(right) is str and type(left) is int and left >= 0:
            return right * left
        raise ValueError("BAD repeats a text by a whole number only")
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        items = [_literal_value(item) for item in node.elts]
        if isinstance(node, ast.List):
            return items
        if isinstance(node, ast.Tuple):
            return tuple(items)
        return set(items)
    if isinstance(node, ast.Dict):
        return {_literal_value(key): _literal_value(item)
                for key, item in zip(node.keys, node.values)
                if key is not None}
    raise ValueError("BAD is a literal")


def _bad_node(tree: ast.AST) -> ast.Assign | None:
    """The assignment of BAD at the top of a validator."""
    return next((item for item in getattr(tree, "body", [])
                 if isinstance(item, ast.Assign) and len(item.targets) == 1
                 and isinstance(item.targets[0], ast.Name) and item.targets[0].id == "BAD"), None)


def _bad_from_tree(tree: ast.AST) -> tuple[list[tuple[dict, list[tuple[str, str]]]] | None, str | None, int]:
    """The BAD assignment as samples of settings and (path, text) pairs, or its error and line."""
    node = _bad_node(tree)
    if node is None:
        return None, BAD_LITERAL, 1
    try:
        value = _literal_value(node.value)
    except (ValueError, TypeError, RecursionError):
        return None, BAD_LITERAL, node.lineno
    if not isinstance(value, (str, dict, list)):
        return None, "a BAD text, a list of texts or a mapping of paths to texts", node.lineno
    items = value if isinstance(value, list) else [value]
    samples = [_bad_sample(item) for item in items]
    for item, sample in zip(items, samples):
        if sample is None:
            return None, BAD_PATHS if isinstance(item, dict) else BAD_EMPTY, node.lineno
    return (samples, None, node.lineno) if samples else (None, BAD_EMPTY, node.lineno)


def bad_rest(text: str) -> str | None:
    """The validator source outside its BAD assignment, for sample comparison."""
    try:
        node = _bad_node(ast.parse(text))
    except SyntaxError:
        return None
    segment = ast.get_source_segment(text, node) if node is not None else None
    return text.replace(segment, "<BAD>", 1) if segment else None
