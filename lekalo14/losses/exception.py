"""A new exception."""
from __future__ import annotations

from .base import Change, Loss

GUARDS = ("exceptions",)


def loss(change: Change) -> list[Loss]:
    """A new exception permits an error that was not permitted before."""
    old, now = change.base.config, change.now.config
    losses: list[Loss] = []
    for file, entries in now.exceptions.items():
        before = old.exceptions.get(file, {})
        for name, (_why, line) in entries.items():
            if name not in before:
                change.touch(file)
                losses.append(Loss(file, line, f"exception {file}: {name} is new",
                                   "remove the exception, or ask a person to consent"))
    return losses
