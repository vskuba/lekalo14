"""A path of `except` that is new: files leave the pattern."""
from __future__ import annotations

from .base import Change, Loss

GUARDS = ("pattern.except",)


def loss(change: Change) -> list[Loss]:
    """New except paths take files out of the pattern."""
    losses: list[Loss] = []
    for name, pattern, later in change.kept_patterns():
        before = {gap.raw for gap in pattern.get("except", [])}
        after = {gap.raw for gap in later.get("except", [])}
        for raw in sorted(after - before):
            losses.append(Loss(later["file"], later["line"],
                               f"pattern {name}: except {raw} is wider",
                               f"remove {raw!r} from except, or ask a person to consent"))
    return losses
