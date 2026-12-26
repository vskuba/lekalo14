"""What no group took: the pattern `other`, listing the rest by name."""
from __future__ import annotations

from .base import Draft


def step(draft: Draft) -> Draft:
    """Collect every path no earlier step took into one pattern named `other`."""
    taken = draft.taken
    rest = [path for path in draft.paths if path not in taken]
    if rest:
        draft.patterns.append({"name": "other", "path": None, "paths": [], "files": rest,
                               "lines": [], "except": [], "total": len(rest)})
    return draft
