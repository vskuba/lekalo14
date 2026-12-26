"""A demand lost from a pattern that has no files yet: no file can show the loss."""
from __future__ import annotations

from .base import Change, Loss, line_demand

GUARDS = ("pattern.validators", "place.contain", "place.not_contain")


def loss(change: Change) -> list[Loss]:
    """The lines and the validators a pattern without files no longer demands."""
    checks = {check[1:] for check in change.base.checks}
    losses: list[Loss] = []
    for name, pattern, later in change.kept_patterns():
        kept = {line_demand(req) for req in later.get("requirements", [])}
        lost = {line_demand(req): req for req in pattern.get("requirements", [])}
        losses += [Loss(later["file"], later["line"], f"pattern {name}: lost {line}",
                        f"put {req['gap'].raw!r} back under {req['place']}: {line.split()[0]}, "
                        "or ask a person to consent")
                   for line, req in lost.items()
                   if line not in kept and (name, line) not in checks]
        losses += [Loss(later["file"], later["line"],
                        f"pattern {name}: validator {ask['name']} is no longer run",
                        f"put {ask['name']!r} back in validators, or ask a person to consent")
                   for ask in pattern.get("validators", [])
                   if ask not in later.get("validators", [])
                   and (name, f"validator {ask['name']}") not in checks]
    return losses
