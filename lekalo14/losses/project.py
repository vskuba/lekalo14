"""A lower format or a softer profile."""
from __future__ import annotations

from .base import Change, Loss

GUARDS = ("format", "profile")


def loss(change: Change) -> list[Loss]:
    """A lower format or a softer profile is a loss of the description itself."""
    old, now = change.base.config, change.now.config
    losses: list[Loss] = []
    if now.format < old.format:
        losses.append(Loss(".lekalo14/project.yaml", 1,
                           f"format {old.format} -> {now.format} is lower",
                           "raise format back, or ask a person to consent"))
    if old.profile == "strict" and now.profile == "soft":
        losses.append(Loss(".lekalo14/project.yaml", 1,
                           "profile strict -> soft is softer",
                           "put profile: strict back, or ask a person to consent"))
    return losses
