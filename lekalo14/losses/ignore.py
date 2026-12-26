"""A new path nobody checks."""
from __future__ import annotations

from .base import Change, Loss

GUARDS = ("ignore", "ignore.files")


def loss(change: Change) -> list[Loss]:
    """A new ignore path takes files out of every project pattern."""
    old, now = change.base.config, change.now.config
    losses: list[Loss] = []
    for entry in now.ignore:
        if not any(entry["files"] == old_entry["files"] for old_entry in old.ignore):
            for gap in entry["files"]:
                losses.append(Loss(".lekalo14/project.yaml", entry["line"],
                                   f"ignore {gap.raw} is new",
                                   "remove the ignore, or ask a person to consent"))
    return losses
