"""A pattern that is gone."""
from __future__ import annotations

from .base import Change, Loss

GUARDS = ("patterns",)


def loss(change: Change) -> list[Loss]:
    """A project pattern of the base that is not described any more."""
    return [Loss(pattern["file"], pattern["line"], f"pattern {name} is gone",
                 "put the pattern back, or ask a person to consent")
            for name, pattern in sorted(change.base.config.patterns.items())
            if not pattern.get("builtin") and name not in change.now.config.patterns]
