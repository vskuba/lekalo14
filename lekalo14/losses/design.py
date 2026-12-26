"""A design pattern that demands less."""
from __future__ import annotations

from ..design import design_losses
from .base import Change, Loss

GUARDS = ("designs",)


def loss(change: Change) -> list[Loss]:
    """A design pattern that demands less than before."""
    return [Loss(file, line, detail, "put the line back, or ask a person to consent")
            for file, line, detail in design_losses(change.base.config.designs, change.now.config.designs)]
