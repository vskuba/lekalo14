"""Read file texts and infer the lines a pattern requires.

Search: infer required lines, draft pattern lines
Documentation: lekalo14_propose
"""
from __future__ import annotations

import ast
from pathlib import Path

from ..gaps import GapError, gaps_line


def propose_lines(root, files):
    """Required lines: labels and the few beginnings, when they stand in 9 of 10 files.

    Search: infer required lines, draft pattern lines
    """
    root = Path(root)
    texts = {path: _read(root / path) for path in files}
    texts = {path: text for path, text in texts.items() if text is not None}
    files = sorted(texts)
    if len(files) < 3:
        return []
    sources = {path: _sources(texts[path], path) for path in files}
    candidates = {"# * — *", "# *", "> *", "def test_*(*"}
    for path in files:
        for line in sources[path]["doc"].splitlines():
            if ": " in line:
                candidate = line.split(": ", 1)[0] + ": *"
                try:
                    gaps_line(candidate)
                except GapError:
                    continue
                candidates.add(candidate)
    found = []
    for candidate in candidates:
        count = sum(_stands_source(sources[path], candidate) for path in files)
        if count * 10 < len(files) * 9:
            continue
        py = Path(files[0]).suffix == ".py"
        field = "code" if candidate == "def test_*(*" else ("comment" if py else "text")
        found.append({"line": candidate, "count": count, "field": field})
    found = [item for item in found if not any(
        other is not item and other["count"] == item["count"]
        and other["line"].startswith(item["line"]) for other in found)]
    found.sort(key=lambda item: (-item["count"], item["line"]))
    return found[:4]


def _read(path):
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _sources(text, path):
    """The docstring text and the code text a line candidate may stand in."""
    code = "\n".join(line.strip() for line in text.splitlines()[:40])
    if Path(path).suffix != ".py":
        return {"doc": code, "code": code}
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return {"doc": "", "code": code}
    found = ast.get_docstring(tree, clean=False) or ""
    return {"doc": "\n".join(line.strip() for line in found.splitlines()[:40]), "code": code}


def _stands_source(source, candidate):
    """Whether a candidate stands in the given source text."""
    where = "code" if candidate == "def test_*(*" else "doc"
    try:
        return bool(gaps_line(candidate).lines(source[where]))
    except GapError:
        return False
