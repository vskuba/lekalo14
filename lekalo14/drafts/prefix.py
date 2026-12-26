"""Join patterns with no lines that share a fixed parent of three segments or more."""
from __future__ import annotations

from .base import Draft


def step(draft: Draft) -> Draft:
    """Join line-free patterns under one shared fixed parent into one place pattern."""
    draft.patterns = _merge_free_prefix(draft.patterns)
    return draft


def _merge_free_prefix(patterns):
    """Join patterns with no lines that share a fixed parent of three segments or more."""
    out = list(patterns)
    changed = True
    while changed:
        changed = False
        for index, first in enumerate(out):
            if first["path"] is None or first["lines"]:
                continue
            for second in out[index + 1:]:
                if second["path"] is None or second["lines"]:
                    continue
                prefix = []
                for one, two in zip(first["path"].split("/"), second["path"].split("/")):
                    if one == two and "{" not in one and "*" not in one:
                        prefix.append(one)
                    else:
                        break
                if len(prefix) < 3:
                    continue
                first["path"] = "/".join(prefix) + "/**"
                first["paths"] = [first["path"]]
                first["files"] = sorted(set(first["files"] + second["files"]))
                first["except"] = sorted(set(first.get("except", [])) |
                                         set(second.get("except", [])))
                first["total"] = first.get("total", len(first["files"])) + \
                    second.get("total", len(second["files"]))
                for other in out:
                    if other["path"] is None:
                        other["files"] = [path for path in other["files"]
                                          if path not in first["files"]]
                        other["total"] = len(other["files"])
                out.remove(second)
                changed = True
                break
            if changed:
                break
    return out
