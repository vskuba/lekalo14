"""A validator or a helper that is gone or whose text changed."""
from __future__ import annotations

import hashlib
from pathlib import Path

from ..config import bad_literal, bad_rest
from ..modules import helper_users
from ..read import Error
from ..view import cache_text
from .base import Change, Loss, code_under, helper_import_text

GUARDS = ("code_hashes",)


def loss(change: Change) -> list[Loss]:
    """Both folders of code, and the files their validators judge."""
    losses, weak = [], []
    for kind, label in (("validators", "validator"), ("helpers", "helper")):
        one_losses, one_weak = _code_file_losses(change, kind, label)
        losses.extend(one_losses)
        weak.extend(one_weak)
    change.weak.extend({(error.file, error.line, error.name, error.expected): error for error in weak}.values())
    for one in losses:
        _mark_judged(one, change)
    return losses


def _mark_judged(one: Loss, change: Change) -> None:
    """The files a changed validator judges; a helper may stand behind any of them."""
    name = one.file.removeprefix(".lekalo14/validators/").removesuffix(".py")
    for rel, reqs in change.now.rule_demands.items():
        asked = [req.split()[1] for req in reqs if req.startswith("validator ")]
        if name in asked if one.kind == "validator" else asked:
            change.affected.add(rel)


def _code_file_losses(change: Change, kind: str, label: str):
    """Validators and helpers use one block: gone or changed text is a loss."""
    old_folder, now_root = change.base.config.folder, change.now.config.root
    code_moves, cache, timeout = change.code_moves, change.cache, change.now.config.timeout
    losses: list[Loss] = []
    weak: list[Error] = []
    old_dir = old_folder / kind
    new_dir = now_root / ".lekalo14" / kind
    old_files = code_under(old_dir)
    new_files = code_under(new_dir)
    moves = code_moves[kind]
    for old_id, path in sorted(old_files.items()):
        old_text = path.read_text(encoding="utf-8")
        new_id = old_id if old_id in new_files else moves.get(old_id)
        if new_id is None:
            losses.append(Loss(f".lekalo14/{kind}/{old_id}.py", 1,
                               f"{label} {old_id} is gone (old {_fingerprint(old_text)})",
                               f"put the old {label} back, or ask a person to consent",
                               kind=label))
            continue
        new_text = cache_text(cache, now_root, f".lekalo14/{kind}/{new_id}.py")[0] or ""
        if old_text == new_text or kind == "validators" \
                and helper_import_text(old_text, code_moves["helpers"]) == new_text:
            continue
        users = [old_id] if kind == "validators" else helper_users(
            old_folder.parent, old_id, sorted(code_under(old_folder / "validators")))
        tested, weak_here = _probe_users(users, old_folder, now_root, timeout, cache,
                                         code_moves["validators"])
        weak.extend(weak_here)
        if kind == "validators" and old_id == new_id \
                and _samples_added_only(old_text, new_text) and not weak_here:
            continue
        shown = old_id if old_id == new_id else f"{old_id} -> {new_id}"
        detail = (f"{label} {shown} text changed "
                  f"(old {_fingerprint(old_text)}, new {_fingerprint(new_text)})")
        if tested and not weak_here:
            detail += "; every old bad example is still caught"
        losses.append(Loss(f".lekalo14/{kind}/{new_id}.py", 1, detail,
                           f"put the old {label} back, or ask a person to consent",
                           kind=label))
    return losses, weak


def _probe_users(users: list[str], old_folder: Path, now_root: Path, timeout: int, cache,
                 moves: dict[str, str]) -> tuple[int, list[Error]]:
    """Ask the present validators about their old bad examples: how many had some, and the errors."""
    from ..runner import _probe_old_samples
    tested, weak = 0, []
    for user in users:
        new_user = moves.get(user, user)
        old_file = old_folder / "validators" / f"{user}.py"
        if not old_file.is_file() \
                or not (now_root / ".lekalo14" / "validators" / f"{new_user}.py").is_file():
            continue
        samples, _error, _line = bad_literal(old_file.read_text(encoding="utf-8"))
        if samples:
            tested += 1
            weak.extend(_probe_old_samples(now_root, new_user, samples, timeout,
                                           isolation=cache.isolation))
    return tested, weak


def _samples_added_only(old_text: str, new_text: str) -> bool:
    """True when only BAD gained samples and the rest of the validator is unchanged."""
    old_samples, old_error, _ = bad_literal(old_text)
    new_samples, new_error, _ = bad_literal(new_text)
    if old_error is not None or new_error is not None:
        return False
    if bad_rest(old_text) != bad_rest(new_text):
        return False
    if len(new_samples) < len(old_samples):
        return False
    position = 0
    for sample in new_samples:
        if position < len(old_samples) and sample == old_samples[position]:
            position += 1
    return position == len(old_samples)


def _fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
