"""A line or a validator a file had to pass and no longer has to, and a file that changed its pattern."""
from __future__ import annotations

from ..config import Config
from ..files import matching_patterns
from .base import Change, Loss, Snapshot, line_demand, pattern_file, validator_demand

GUARDS = ("pattern.comment", "pattern.code", "pattern.text", "pattern.anywhere",
          "pattern.validators", "place.contain", "place.not_contain")


def loss(change: Change) -> list[Loss]:
    """Every demand a file had at the base and no longer has, plus moved files."""
    base, now = change.base, change.now
    now_names = set(now.names)
    lost: list[tuple[str, str, str]] = []
    owner_lost: dict[str, list[str]] = {}
    moves: list[tuple[str, str, str, bool]] = []
    for file in sorted(base.names):
        if pattern_file(file):
            continue
        base_rules = base.rule_demands.get(file, frozenset())
        base_full = base.demands.get(file, frozenset())
        base_owners = base.owners.get(file, ())
        target = file if file in now_names else change.targets.get(file)
        if target is None:
            for req in sorted(base_rules):
                lost.append((file, _req_owner(file, req, base.config), req))
            if not base_rules:
                for old in base_owners:
                    owner_lost.setdefault(old, []).append(file)
            continue
        now_rules = now.rule_demands.get(target, frozenset())
        now_full = now.demands.get(target, frozenset())
        now_owners = now.owners.get(target, ())
        missing = [old for old in base_owners if old not in now_owners]
        added = [new for new in now_owners if new not in base_owners]
        moved = bool(missing and (added or now_owners))
        lost_here = sorted(base_rules - now_rules)
        for req in lost_here:
            owner = "" if moved else _req_owner(file, req, base.config)
            lost.append((target, owner, req))
        if moved:
            new_names = added or [new for new in now_owners if new not in missing]
            moves.append((target, ", ".join(missing), ", ".join(new_names),
                          not lost_here))
        elif missing:
            for old in missing:
                owner_lost.setdefault(old, []).append(target)
        if moved or (base_full - now_full):
            change.affected.add(target)
    losses = _group_losses(lost, now)
    losses.extend(_move_losses(moves, now))
    for pattern, files in sorted(owner_lost.items()):
        losses.append(_check_loss_group(pattern, "owner", sorted(files), now))
    return losses


def _req_owner(file: str, requirement: str, config: Config) -> str:
    """The pattern that asked one requirement of a base file."""
    for owner, pattern, _captures in matching_patterns(file, config):
        for req in pattern.get("requirements", []):
            if line_demand(req) == requirement:
                return owner
        for ask in pattern.get("validators", []):
            if validator_demand(ask) == requirement:
                return owner
    return "?"


def _move_losses(entries: list[tuple[str, str, str, bool]], now: Snapshot) -> list[Loss]:
    """One line per owner change, grouped over files that changed the same way."""
    groups: dict[tuple[str, str, bool], list[str]] = {}
    for file, old, new, kept in entries:
        groups.setdefault((old, new, kept), []).append(file)
    return [_move_loss(old, new, sorted(files), kept, now)
            for (old, new, kept), files in sorted(groups.items())]


def _move_loss(old: str, new: str, files: list[str], kept: bool, now: Snapshot) -> Loss:
    """The line for files whose owner changed while the demands stayed or shrank."""
    return Loss(files[0], 1, f"{_which(files, now)[0]}: moved from pattern {old} to {new}"
                             f"{', every demand kept' if kept else ''}",
                "put the rule back, or ask a person to consent")


def _group_losses(lost: list[tuple[str, str, str]], now: Snapshot) -> list[Loss]:
    """Group one lost demand over many files into one junior-readable line."""
    groups: dict[tuple[str, str], list[str]] = {}
    for file, pattern, requirement in lost:
        groups.setdefault((pattern, requirement), []).append(file)
    return [_check_loss_group(pattern, requirement, sorted(files), now)
            for (pattern, requirement), files in sorted(groups.items())]


def _check_loss_group(pattern: str, requirement: str, files: list[str],
                      now: Snapshot) -> Loss:
    """One human line for one requirement lost on one or many files."""
    if requirement == "owner":
        detail = _owner_loss(pattern, files, now)
    else:
        detail = _rule_loss(pattern, requirement, files, now)
    return Loss(files[0], 1, detail,
                "put the rule back, or ask a person to consent")


def _which(files: list[str], now: Snapshot) -> tuple[str, bool]:
    """How a loss names its files, and whether all of them are deleted."""
    gone = all(file not in now.names for file in files)
    if len(files) == 1:
        return files[0] + " is deleted" * gone, gone
    return f"{len(files)} files ({', '.join(files[:3])})" + " are deleted" * gone, gone


def _owner_loss(pattern: str, files: list[str], now: Snapshot) -> str:
    """The line for files that are no longer owned by a pattern."""
    it = "it" if len(files) == 1 else "them"
    return f"{_which(files, now)[0]}: owner pattern {pattern} no longer checks {it}"


def _rule_loss(pattern: str, requirement: str, files: list[str], now: Snapshot) -> str:
    """The line for a contain, not_contain or validator lost on files."""
    kind, _sep, rest = requirement.partition(" ")
    if kind == "validator":
        what, where = f"validator {rest} is no longer run", ""
    else:
        place, _colon, raw = rest.partition(":")
        where = {"comment": " in its comments", "code": " in its code", "text": " in its text",
                 "anywhere": " anywhere in the file"}[place]
        what = f'"{raw}" is no longer {"forbidden" if kind == "not_contain" else "checked"}'
    which, gone = _which(files, now)
    if gone:
        return f"{which}: {what}"
    return f"{which}: {what}{where}" + (f" (pattern {pattern})" if pattern else "")

