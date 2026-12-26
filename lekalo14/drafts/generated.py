"""Folders with names made by a tool: a place pattern with a gap, not a name."""
from __future__ import annotations

import re
from pathlib import Path

from .base import Draft, _clean_name


def step(draft: Draft) -> Draft:
    """Take the folders holding only generated names as patterns of their place."""
    draft.patterns.extend(_generated_patterns(draft.paths))
    return draft


def _is_generated(path: str) -> bool:
    """A name made by a tool: hex digits, a date, or a number only."""
    stem = Path(path).stem
    if stem.isdigit():
        return True
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}([._-].*)?", stem):
        return True
    return bool(re.fullmatch(r"[0-9a-fA-F]{12,}", stem)) and any(ch.isdigit() for ch in stem)


def _generated_patterns(paths: list[str]) -> list[dict]:
    """A pattern with a gap for each folder holding only generated names."""
    by_folder: dict[tuple[str, str], list[str]] = {}
    for path in paths:
        if _is_generated(path):
            by_folder.setdefault((str(Path(path).parent), Path(path).suffix), []).append(path)
    patterns = []
    for (parent, suffix), files in sorted(by_folder.items()):
        if any(not _is_generated(path) for path in paths
               if str(Path(path).parent) == parent):
            continue
        raw = f"{parent}/{{name}}{suffix}" if parent != "." else f"{{name}}{suffix}"
        patterns.append({"name": _clean_name(parent.rsplit("/", 1)[-1]) or "generated",
                         "path": raw, "paths": [raw], "files": sorted(files),
                         "lines": [], "except": [], "total": len(files)})
    return patterns
