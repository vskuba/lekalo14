"""The ratchet: a check never goes away without a word."""
from __future__ import annotations

import io
import tarfile
import tempfile
from collections.abc import Iterable
from pathlib import Path

from .config import Config, config_read
from .files import _owner, git_run, list_files
from .gaps import Gaps
from .read import Fault


def list_checks(config: Config, names: Iterable[str]) -> set[tuple[str, str]]:
    """The checks of the description over the present files, as (file, requirement)."""
    checks: set[tuple[str, str]] = set()
    for rel in names:
        owner, _captures, _competing = _owner(rel, config)
        if owner is None:
            continue
        pattern = config.patterns.get(owner, {})
        if pattern.get("type") == "free":
            continue
        checks.add((rel, f"owner {owner}"))
        for req in pattern.get("requirements", []):
            if req["advice"]:
                continue
            checks.add((rel, f"{req['zone']}:{req['gap'].raw}"))
        for field_name in ("test", "doc", "tests", "read_by"):
            field = pattern.get("type_fields", {}).get(field_name)
            if field and field.get("path") is not None:
                checks.add((rel, f"type {field_name}: {field['path'].raw}"))
        if isinstance(pattern.get("uses"), list):
            checks.add((rel, "uses"))
    return checks


def ratchet(root: Path, base: str | None = None) -> list[Fault] | None:
    """Lost checks between base and now; None for no history, [] when joining."""
    ref = base or _base_ref(root)
    if ref is None:
        return None
    names = _git_names(root, ref)
    if not any(name.startswith(".lekalo14/") for name in names):
        return []
    with tempfile.TemporaryDirectory() as tmp:
        base_root = Path(tmp) / "base"
        base_root.mkdir()
        if _unpack(root, ref, base_root) is None:
            return [_unreadable(ref, "the description could not be read")]
        config, errors = config_read(base_root)
        if errors or config is None:
            reason = "; ".join(f"{f.file}:{f.line}: {f.expected}" for f in errors[:2])
            return [_unreadable(ref, reason or "the description is missing")]
        base_checks = list_checks(config, names)
        present, _fault = list_files(root)
        now_config, now_errors = config_read(root)
        if now_errors or now_config is None:
            return None
        now_checks = list_checks(now_config, present)
        allowed = {(f, name) for f, entries in now_config.allowed.items()
                   for name in entries}
        return [Fault(f, 1, "ratchet", f"the check {req!r} is lost",
                      "bring it back, or allow it with a reason", detail=req)
                for f, req in sorted(base_checks - now_checks - allowed)]


def _unreadable(ref: str, reason: str) -> Fault:
    """The base description exists but cannot be read: an error with the reason."""
    return Fault(".lekalo14", 1, "ratchet",
                 f"a readable description on {ref} ({reason})",
                 "fix the description on the main branch")


def summary(root: Path, base: str | None = None) -> str:
    """The summary line: checks before, now, lost and added."""
    ref = base or _base_ref(root)
    if ref is None:
        return "checks: no base"
    with tempfile.TemporaryDirectory() as tmp:
        base_root = Path(tmp) / "base"
        base_root.mkdir()
        if _unpack(root, ref, base_root) is None:
            return "checks: no base"
        config, errors = config_read(base_root)
        if errors or config is None:
            return "checks: no base"
        before = list_checks(config, _git_names(root, ref))
        now_config, now_errors = config_read(root)
        if now_errors or now_config is None:
            return "checks: no base"
        present, _fault = list_files(root)
        now = list_checks(now_config, present)
        return f"checks: {len(before)} before, {len(now)} now: {len(before - now)} lost, {len(now - before)} added"


def _base_ref(root: Path) -> str | None:
    """The description before this work, in the order of the contract § 5.2."""
    for candidate in _remote_defaults(root):
        if _commit_exists(root, candidate):
            return candidate
    if _current_branch(root) not in ("main", "master"):
        for candidate in ("main", "master"):
            if _commit_exists(root, candidate):
                return candidate
    return _previous_description(root)


def _remote_defaults(root: Path) -> list[str]:
    """The remote's default branch: origin/HEAD, else origin/main, origin/master."""
    out = _git_stdout(root, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD")
    return ([out] if out else []) + ["origin/main", "origin/master"]


def _current_branch(root: Path) -> str:
    """The checked-out branch name, or an empty string when detached."""
    return _git_stdout(root, "symbolic-ref", "-q", "--short", "HEAD")


def _commit_exists(root: Path, ref: str) -> bool:
    """Whether ref names a commit."""
    try:
        out = git_run(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    except OSError:
        return False
    return out.returncode == 0 and bool(out.stdout.strip())


def _git_stdout(root: Path, *args: str) -> str:
    """The stripped first line of a git command, empty when it fails."""
    try:
        out = git_run(root, *args)
    except OSError:
        return ""
    return out.stdout.decode().strip() if out.returncode == 0 else ""


def _previous_description(root: Path) -> str | None:
    """The commit before the last change of .lekalo14, or HEAD when it is not committed."""
    try:
        status = git_run(root, "status", "--porcelain", "--", ".lekalo14")
        if status.returncode == 0 and status.stdout.strip():
            return _git_stdout(root, "rev-parse", "--verify", "HEAD") or None
        log = git_run(root, "log", "-n", "1", "--format=%H", "--", ".lekalo14")
    except OSError:
        return None
    if log.returncode != 0 or not log.stdout.strip():
        return None
    last = log.stdout.decode().strip().splitlines()[0]
    parent = _git_stdout(root, "rev-parse", "--verify", "--quiet", f"{last}^")
    return parent or last


def _git_names(root: Path, ref: str) -> list[str]:
    try:
        out = git_run(root, "ls-tree", "-r", "--name-only", "-z", ref)
    except OSError:
        return []
    if out.returncode != 0:
        return []
    return [name for name in out.stdout.decode().split("\0") if name]


def _unpack(root: Path, ref: str, dest: Path) -> bool:
    """Write only the .lekalo14 files at ref into dest, with one git archive process."""
    try:
        run = git_run(root, "archive", "--format=tar", ref, "--", ".lekalo14")
    except OSError:
        return False
    if run.returncode != 0 or not run.stdout:
        return dest.joinpath(".lekalo14/project.yaml").exists()
    try:
        with tarfile.open(fileobj=io.BytesIO(run.stdout), mode="r:") as archive:
            for member in archive.getmembers():
                rel = member.name
                parts = Path(rel).parts
                if not member.isfile() or not rel.startswith(".lekalo14/") \
                        or ".." in parts or rel.startswith("/"):
                    continue
                extracted = archive.extractfile(member)
                if extracted is None:
                    continue
                target = dest / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(extracted.read())
    except (tarfile.TarError, OSError, ValueError):
        return False
    return dest.joinpath(".lekalo14/project.yaml").exists()
