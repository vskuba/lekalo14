"""A path of `files` that is gone or became narrower."""
from __future__ import annotations

from .base import Change, Loss

GUARDS = ("pattern.files",)


def loss(change: Change) -> list[Loss]:
    """Files paths that disappeared or became narrower."""
    losses: list[Loss] = []
    for name, pattern, later in change.kept_patterns():
        before = {gap.raw for gap in pattern.get("files", [])}
        after = {gap.raw for gap in later.get("files", [])}
        for raw in sorted(before - after):
            if _rename_exact(raw, name, change):
                continue
            if _raw_covered(raw, later):
                continue
            losses.append(Loss(later["file"], later["line"],
                               f"pattern {name}: files {raw} is gone",
                               f"put {raw!r} back under files, or ask a person to consent"))
    return losses


def _rename_exact(raw: str, pattern: str, change: Change) -> bool:
    """A literal files path changed only because the same file got a new name."""
    if any(ch in raw for ch in "*{") or raw in change.now.names:
        return False
    target = change.targets.get(raw)
    if target is None:
        return False
    checks = [item for item in change.base.checks if item[0] == raw and item[1] == pattern]
    if not checks:
        return False
    return all((target, pattern, requirement) in change.now.checks
               for _file, _pattern, requirement in checks)


def _raw_covered(raw: str, later: dict) -> bool:
    """Whether the new files paths of a pattern cover every path the old raw allowed."""
    new = later.get("files", [])
    return bool(new) and all(any(gap.match(sample) is not None for gap in new)
                             for sample in _path_samples(raw))


def _path_samples(raw: str) -> list[str]:
    """A few concrete paths a path pattern allows, enough to tell widening from narrowing."""
    found = [""]
    for segment in raw.split("/"):
        if segment == "**":
            choices = [[], ["x"], ["a", "b"]]
        else:
            variants = [segment]
            if "*" in segment or "{" in segment:
                made = []
                for value in ("x", "y"):
                    one = segment.replace("*", value)
                    one = one.replace("{name?}", value).replace("{name}", value)
                    if "{" not in one and one not in made:
                        made.append(one)
                variants = made or variants
            choices = [[one] for one in variants]
        next_found = []
        for head in found:
            for choice in choices:
                piece = "/".join(choice)
                if not piece:
                    next_found.append(head)
                elif not head:
                    next_found.append(piece)
                else:
                    next_found.append(head + "/" + piece)
        found = next_found[:64]
    return [item for item in found if item]
