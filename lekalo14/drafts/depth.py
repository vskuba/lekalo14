"""Join groups under one folder that differ by one gap level and agree on lines."""
from __future__ import annotations

from pathlib import Path

from .base import Draft, _key


def step(draft: Draft) -> Draft:
    """Join patterns that differ by one folder level and agree on their lines."""
    draft.patterns = _merge_depth(draft.patterns)
    return draft


def _merge_depth(patterns):
    """Join groups under one folder that differ by one gap level and agree on lines."""
    out = []
    for pattern in patterns:
        if pattern["path"] is None:
            out.append(pattern)
            continue
        for kept in out:
            if kept["path"] is not None and _depth_family(kept, pattern):
                kept["paths"] = sorted(set(kept["paths"] + pattern["paths"]))
                kept["files"] = sorted(set(kept["files"] + pattern["files"]))
                kept["total"] = kept.get("total", len(kept["files"])) + \
                    pattern.get("total", len(pattern["files"]))
                if len(kept["path"].split("/")) > len(pattern["path"].split("/")):
                    kept["path"], kept["name"] = pattern["path"], pattern["name"]
                break
        else:
            out.append(pattern)
    return out


def _depth_family(first, second):
    """Whether one path only adds one folder under the common fixed parent folder."""
    if Path(first["files"][0]).suffix != Path(second["files"][0]).suffix:
        return False
    if _key(first["files"][0])[3] != _key(second["files"][0])[3]:
        return False
    first_lines = sorted((item["line"], item["field"]) for item in first["lines"])
    second_lines = sorted((item["line"], item["field"]) for item in second["lines"])
    if first_lines != second_lines:
        return False
    return any(_paths_are_depth(one, two) for one in first["paths"] for two in second["paths"])


def _paths_are_depth(first, second):
    """One path is the other plus one folder under a common fixed parent."""
    one, two = first.split("/")[:-1], second.split("/")[:-1]
    common = 0
    while common < min(len(one), len(two)) and one[common] == two[common] and not (
            "{" in one[common] or "*" in one[common]):
        common += 1
    if common == 0:
        return False
    one, two = one[common:], two[common:]
    if len(one) > len(two):
        one, two = two, one
    return len(two) == len(one) + 1 and two[:len(one)] == one
