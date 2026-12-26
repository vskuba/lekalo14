"""Debt that grew."""
from __future__ import annotations

from .base import Change, Loss

GUARDS = ("debt",)


def loss(change: Change) -> list[Loss]:
    """Debt that grew or changed its value is a new permission."""
    old, now = change.base.config, change.now.config
    losses: list[Loss] = []
    for file, entries in now.debt.items():
        before = old.debt.get(file, {})
        for name, (value, line) in entries.items():
            if before.get(name, (None,))[0] != value:
                change.touch(file)
                losses.append(Loss(file, line, f"debt {file}: {name}: {value} grew",
                                   "repair the error, or ask a person to consent"))
    return losses
