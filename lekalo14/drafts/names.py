"""No name twice: a repeated pattern name takes a number, a name lekalo14 keeps for itself takes `_file`."""
from __future__ import annotations

import yaml

from ..config import SYSTEM_DIR
from .base import Draft


def step(draft: Draft) -> Draft:
    """Give every pattern a name no earlier pattern in the draft already has."""
    system = yaml.safe_load((SYSTEM_DIR / "patterns.yaml").read_text(encoding="utf-8"))
    kept, seen = {"import", *system}, set()
    for pattern in draft.patterns:
        if pattern["name"] in kept:
            pattern["name"] += "_file"
        base, count = pattern["name"], 2
        while pattern["name"] in seen:
            pattern["name"] = f"{base}_{count}"
            count += 1
        seen.add(pattern["name"])
    return draft
