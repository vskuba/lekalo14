"""No name twice: a repeated pattern name takes a number, starting at two."""
from __future__ import annotations

from .base import Draft


def step(draft: Draft) -> Draft:
    """Give every pattern a name no earlier pattern in the draft already has."""
    seen: set[str] = set()
    for pattern in draft.patterns:
        base, count = pattern["name"], 2
        while pattern["name"] in seen:
            pattern["name"] = f"{base}_{count}"
            count += 1
        seen.add(pattern["name"])
    return draft
