"""The whole order: config, files, requirements and validators, leftovers — one answer."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import warnings
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .config import Config, Error, config_read
from .files import (Cache, FileInfo, _contentless_paths, _is_ignored, assign,
                    git_run, list_files, matching_patterns)
from .view import cache_text


def isolation_works():
    """Probe isolation only when a project has project Python to run."""
    from . import isolation
    return isolation.isolation_works()


_ORIGINAL_ISOLATION_FUNCTIONS = {"isolation_works": isolation_works}


@dataclass
class Stats:
    """What one report judged: files, patterns that own a file, validators asked."""

    files: int = 0
    patterns: int = 0
    validators: int = 0


@dataclass
class Lock:
    """What the second line and the LOST block say about the base."""

    result: object
    stopped: bool
    permitted: bool
    provided: str | None
    unreadable: bool = False
    command: str | None = None


@dataclass
class Outcome:
    """Everything one check found, before any caller prints it."""

    errors: list[Error]
    soft: list[Error]
    config: Config | None
    cache: Cache
    stats: Stats
    profile: str
    checked: bool
    lock: Lock | None = None
    warnings: list[str] = field(default_factory=list)
    phase1_start: float = 0.0
    phase1_end: float = 0.0
    stop_place: str = ".lekalo14/"


def check_outcome(root, config: Config | None = None, profile: str | None = None,
                  only: str | None = None, base: str | None = None,
                  cache: Cache | None = None, names: list[str] | None = None,
                  stats: Stats | None = None, expected: list[str] | None = None,
                  gitlinks: list[str] | None = None,
                  changed: bool = False) -> Outcome:
    """The one order: config and phase one, files, requirements, ratchet, filters."""
    if only and base is not None:
        raise ValueError("--only cannot be combined with --base: --only would hide the lock")
    root = Path(root).resolve()
    cache = cache or Cache()
    stats = stats if stats is not None else Stats()
    phase1_start = time.perf_counter()
    if _has_project_python(root):
        status = _isolation_call("isolation_works")()
        cache.isolation = status
        if base is not None:
            ok, reason = _isolation_state(status)
            if not ok:
                return Outcome([Error(
                    ".lekalo14", 1, "check",
                    f"validators need isolation on this machine, and it is not available: {reason}",
                    "run without --base: the validators would run without isolation")],
                    [], None, cache, stats, profile or "soft", False,
                    phase1_start=phase1_start, phase1_end=time.perf_counter())
    config, config_errors = _config_phase(root, config, cache)
    phase1_end = time.perf_counter()
    profile = profile or (config.profile if config is not None else "soft")
    visible = _visible_errors(config_errors, profile)
    if visible:
        return Outcome(_sorted(visible), [], config, cache, stats, profile, False,
                       phase1_start=phase1_start, phase1_end=phase1_end)
    if config is None:
        return Outcome([], [], None, cache, stats, profile, True,
                       phase1_start=phase1_start, phase1_end=phase1_end)
    isolation_note = None
    if _needs_isolation(root, config):
        status = cache.isolation
        if status is None:
            status = _isolation_call("isolation_works")()
            cache.isolation = status
        ok, reason = _isolation_state(status)
        if not ok:
            if base is not None:
                return Outcome([Error(
                    ".lekalo14", 1, "check",
                    f"validators need isolation on this machine, and it is not available: {reason}",
                    "run without --base: the validators would run without isolation")],
                    [], config, cache, stats, profile, False,
                    phase1_start=phase1_start, phase1_end=phase1_end)
            isolation_note = (f"validators ran without isolation: {reason}")
    if names is None:
        listing = list_files(root)
        names, expected, git_error = listing
        if git_error is not None:
            return Outcome([git_error], [], config, cache, stats, profile, False,
                           phase1_start=phase1_start, phase1_end=phase1_end,
                           stop_place=".")
        if gitlinks is None:
            gitlinks = getattr(listing, "gitlinks", None)
    if getattr(config, "system_only", False):
        names = [name for name in names if name.startswith(".lekalo14/")]
    errors = _report_own(root, names, config, profile, cache, stats, expected,
                         gitlinks or [])
    if only:
        errors = [f for f in errors if f.category in _only_categories(only)]
    result = None
    lock = None
    warnings_out: list[str] = []
    from .ratchet import (consent_matches, consent_value, ratchet_result,
                          unreadable_warning, warning_text)
    result = ratchet_result(root, base, config=config, names=names, cache=cache)
    if isolation_note is not None and isolation_note not in result.notes:
        result.notes.append(isolation_note)
    if result.after == 0:
        from .ratchet import list_checks
        result.after = len(list_checks(
            config, names, without_content=_contentless_paths(root, names, cache)))
    if result.ref is None and base is not None:
        result.ref = base
    ratchet_errors = result.errors
    if base is None and result.status == "lost":
        warnings_out.append(warning_text(result, may_differ=True))
        ratchet_errors = []
    elif base is None and result.status == "unreadable-base":
        warnings_out.append(unreadable_warning(result))
        ratchet_errors = []
    for error in ratchet_errors:
        error.category = "patterns"
    errors.extend(ratchet_errors)
    for error in errors:
        if error.category not in ("files", "structure"):
            error.category = "patterns"
    provided = consent_value(os.environ.get("LEKALO14_CONSENT"))
    stopped = base is not None
    if result.losses:
        lock = Lock(result, stopped, consent_matches(result, provided), provided)
    elif result.status == "unreadable-base":
        lock = Lock(result, stopped, stopped and consent_matches(result, provided),
                    provided, unreadable=True)
    else:
        lock = Lock(result, stopped, False, provided)
    if base is not None and config is not None:
        note = _deploy_watch_note(config)
        if note and note not in result.notes:
            result.notes.append(note)
    if changed:
        errors = _changed_only(root, errors)
    if profile == "soft":
        soft = [f for f in errors if f.soft]
        errors = [f for f in errors if not f.soft]
    else:
        soft = []
    return Outcome(_sorted(errors), _sorted(soft), config, cache, stats, profile, True, lock,
                   warnings_out, phase1_start, phase1_end)


def _isolation_call(name: str):
    """Call the isolation function a test may have patched here or in isolation.py."""
    original = _ORIGINAL_ISOLATION_FUNCTIONS.get(name)
    local = globals().get(name)
    if local is not None and local is not original:
        return local
    from . import isolation
    return getattr(isolation, name)


def _has_project_python(root: Path) -> bool:
    """Whether .lekalo14 already holds validator or helper Python files."""
    folder = root / ".lekalo14"
    for kind in ("validators", "helpers"):
        try:
            if any(path.suffix == ".py" for path in (folder / kind).iterdir() if path.is_file()):
                return True
        except OSError:
            continue
    return False


def _needs_isolation(root: Path, config: Config) -> bool:
    """Whether this project can run validator or helper Python at all."""
    if _has_project_python(root):
        return True
    for pattern in config.patterns.values():
        if pattern.get("builtin"):
            continue
        if pattern.get("validators"):
            return True
    return False


def _isolation_state(status) -> tuple[bool, str]:
    """Read ok and reason from a bool, a tuple or IsolationStatus."""
    if isinstance(status, tuple):
        reason = status[1] if len(status) > 1 else ""
        return bool(status[0]), str(reason)
    reason = getattr(status, "reason", "") if not isinstance(status, bool) else ""
    return bool(status), str(reason)


def _deploy_watch_note(config) -> str | None:
    """The note when no pattern asks the code to keep the lekalo14 command."""
    for pattern in config.patterns.values():
        for req in pattern.get("requirements", []):
            if req.get("place") not in ("code", "anywhere") or req.get("never"):
                continue
            if re.search(r"\blekalo14 check\b", req["gap"].raw):
                return None
    return ("no pattern watches the file that starts lekalo14; an example stands "
            "at the end of .lekalo14/patterns.yaml")


def _changed_only(root: Path, errors: list[Error]) -> list[Error]:
    names, _expected, git_error = list_files(root)
    if git_error is not None:
        return errors
    try:
        diff = git_run(root, "diff", "--name-only", "-z", "HEAD", "--")
        untracked = git_run(root, "ls-files", "-z", "--others", "--exclude-standard", "--")
        if diff.returncode != 0:
            return errors
    except OSError:
        return errors
    changed = {os.fsdecode(p) for p in diff.stdout.split(b"\0") if p}
    changed |= {os.fsdecode(p) for p in untracked.stdout.split(b"\0") if p}
    if any(path.startswith(".lekalo14/") for path in changed):
        return errors
    return [f for f in errors if f.file in changed or f.category == "patterns"]


def lekalo14_report(root, config: Config | None = None, profile: str | None = None,
                    only: str | None = None, base: str | None = None,
                    cache: Cache | None = None, names: list[str] | None = None,
                    stats: Stats | None = None,
                    expected: list[str] | None = None,
                    gitlinks: list[str] | None = None) -> list[Error]:
    """Report every error of a project, in a fresh child when called plain."""
    if only and base is not None:
        raise ValueError("--only cannot be combined with --base: --only would hide the lock")
    root = Path(root).resolve()
    if config is None and cache is None and names is None and stats is None \
            and expected is None and gitlinks is None:
        errors, _warnings = _report_child(root, profile, only, base)
        return errors
    return _report_impl(root, config=config, profile=profile, only=only, base=base,
                        cache=cache, names=names, stats=stats,
                        expected=expected, gitlinks=gitlinks)


def _report_impl(root, config: Config | None = None, profile: str | None = None,
                 only: str | None = None, base: str | None = None,
                 cache: Cache | None = None, names: list[str] | None = None,
                 stats: Stats | None = None,
                 expected: list[str] | None = None,
                 gitlinks: list[str] | None = None) -> list[Error]:
    """The report itself, in this process."""
    return check_outcome(root, config=config, profile=profile, only=only, base=base,
                         cache=cache, names=names, stats=stats,
                         expected=expected, gitlinks=gitlinks).errors


def _config_phase(root: Path, config: Config | None, cache: Cache):
    """Read config and phase one only when the caller has not already done it."""
    if config is not None:
        return config, []
    config, errors = config_read(root, cache)
    if config is not None:
        errors = check_system_config(root, config, cache) + errors
    return config, errors


def _visible_errors(errors: list[Error], profile: str) -> list[Error]:
    """The phase-one errors a profile reports, in stable order."""
    return _sorted([e for e in errors if profile == "strict" or not e.soft])


def _report_own(root: Path, names: list[str], config: Config, profile: str,
                cache: Cache, stats: Stats | None = None,
                expected: list[str] | None = None,
                gitlinks: list[str] | None = None) -> list[Error]:
    """Ownership, requirements, exceptions and debt for every file."""
    from .design import design_errors
    from .judge import judge_requirements
    infos, own_errors = assign(root, names, config, cache, gitlinks or [])
    for error in own_errors:
        error.category = "files"
    own_errors.extend(_judged_mismatch(
        names if expected is None else expected, infos, config))
    req_errors, _hits, asked = judge_requirements(root, infos, config, cache)
    for error in req_errors:
        if error.category != "patterns":
            error.category = "structure"
    if stats is not None:
        stats.files = len(infos)
        stats.patterns = len({name for info in infos for name, _captures in info.matches
                              if not config.patterns.get(name, {}).get("builtin")})
        stats.validators = len(asked)
    errors = own_errors + req_errors + list(config.todo_errors)
    errors += design_errors(infos, config)
    errors = _apply_exceptions(errors, config)
    errors, _paid = _apply_debt(errors, config, profile)
    return errors


def _judged_mismatch(names: list[str], infos: list[FileInfo],
                     config: Config) -> list[Error]:
    """A file git knows but the check did not judge: an error of the check itself."""
    expected = [rel for rel in names if not _is_ignored(rel, config)]
    judged = [info.path for info in infos if not _is_ignored(info.path, config)]
    if len(expected) == len(judged) and set(expected) == set(judged):
        return []
    return [Error(".lekalo14", 1, "check",
                  f"every file git knows judged ({len(expected)} files, judged {len(judged)})",
                  "fix lekalo14: it skipped files")]


def check_system_config(root: Path, config: Config,
                        cache: Cache | None = None) -> list[Error]:
    """Phase one: the system patterns check only the project's .lekalo14 folder."""
    folder = config.folder
    if not folder.is_dir():
        return []
    names = sorted(path.relative_to(root).as_posix()
                   for path in folder.rglob("*") if path.is_file())
    cache = cache or Cache()
    from .judge import judge_requirements
    infos: list[FileInfo] = []
    errors: list[Error] = []
    for rel in names:
        text, read_error = cache_text(cache, root, rel)
        info = FileInfo(path=rel, text=text, read_error=read_error)
        matches = matching_patterns(rel, config, include_project=False)
        info.matches = [(name, captures) for name, _pattern, captures in matches]
        if matches:
            info.owner, info.captures = matches[0][0], matches[0][2]
        else:
            info.owner = None
            errors.append(_system_name_error(rel))
        if read_error is not None:
            errors.append(read_error)
        infos.append(info)
    judged, _hits, _asked = judge_requirements(root, infos, config, cache)
    for error in judged:
        error.system = True
    errors.extend(judged)
    return errors


def _system_name_error(rel: str) -> Error:
    """The name a file in .lekalo14 must have, by the system pattern that owns it."""
    if rel.startswith(".lekalo14/validators/"):
        return Error(rel, 1, "files",
                     "a validator is .lekalo14/validators/{subject}_{check}.py, two words or more",
                     "name it, for example search_names.py")
    if rel.startswith(".lekalo14/helpers/"):
        return Error(rel, 1, "files",
                     "a helper is .lekalo14/helpers/{subject}_{what}.py, two words or more",
                     "name it, for example line_limit.py")
    return Error(rel, 1, "files",
                 "a file the system patterns name", "name it as the system pattern says")


def _only_categories(only: str) -> set[str]:
    return {"files": {"files"}, "structure": {"structure"},
            "patterns": {"patterns"}}.get(only, {"files", "structure", "patterns"})


def _sorted(errors: list[Error]) -> list[Error]:
    return sorted(errors, key=lambda f: (f.file, f.line, f.name, f.expected))


def _error_entry(entries: dict, name: str):
    """The exact entry for an error, or an alias that names its pattern."""
    if name in entries:
        return name, entries[name]
    marker = " (pattern "
    if name.endswith(")") and marker in name:
        base, _, pattern = name.rpartition(marker)
        pattern = pattern[:-1]
        for alias in (f"{pattern}: {base}", f"pattern {pattern}: {base}",
                      f"{pattern}/{base}"):
            if alias in entries:
                return alias, entries[alias]
    return None, None


def _apply_exceptions(errors: list[Error], config: Config) -> list[Error]:
    """Exceptions take errors away, one per file, pattern and error name; unused ones error."""
    kept: list[Error] = []
    used: set[tuple[str, str]] = set()
    for error in errors:
        name, entry = _error_entry(config.exceptions.get(error.file, {}), error.name)
        if not getattr(error, "system", False) and entry is not None:
            used.add((error.file, name))
            continue
        kept.append(error)
    for file, entries in config.exceptions.items():
        if file.startswith(".lekalo14/"):
            continue
        for name, (_why, line) in entries.items():
            if (file, name) not in used:
                kept.append(Error(file, line, name, "an exception that is needed",
                                  "drop it, or make the error stand again"))
    return kept


def error_value(error: Error) -> str:
    """What debt records for one error: its detail, else what the error expected."""
    return error.detail or error.expected


def _apply_debt(errors: list[Error], config: Config, profile: str):
    """Old debt forgives the exact error it names; a paid entry stays as an error."""
    kept: list[Error] = []
    used: set[tuple[str, str, str]] = set()
    for error in errors:
        name, entry = _error_entry(config.debt.get(error.file, {}), error.name)
        if not getattr(error, "system", False) and entry is not None \
                and entry[0] == error_value(error):
            used.add((error.file, name, error_value(error)))
            if profile == "soft":
                continue
        kept.append(error)
    for file, entries in config.debt.items():
        if file.startswith(".lekalo14/"):
            continue
        for name, (value, line) in entries.items():
            if (file, name, value) not in used:
                kept.append(Error(file, line, name,
                                  f"the error {value!r} is paid",
                                  "run lekalo14 check --pay"))
    return kept, None


def _child_dead() -> Error:
    """The one error a child that did not answer stands for."""
    return Error(".lekalo14", 1, "check", "a child that finishes",
                 "fix lekalo14: the child died")


def _report_child(root, profile: str | None, only: str | None,
                  base: str | None) -> tuple[list[Error], list[str]]:
    """Run the whole report in a fresh interpreter, errors and warnings as data."""
    env = {key: value for key, value in __import__("os").environ.items()
           if key != "PYTHONPATH"}
    env["PYTHONPATH"] = str(Path(__file__).resolve().parent.parent)
    try:
        run = subprocess.run(
            [sys.executable, "-P", "-c",
             "import sys; from lekalo14.report import _child_main; "
             "_child_main(sys.argv[1], sys.argv[2] or None, sys.argv[3] or None, "
             "sys.argv[4] or None)",
             str(root), profile or "", only or "", base or ""],
            capture_output=True, text=True, env=env)
    except OSError:
        return [_child_dead()], []
    try:
        payload = json.loads(run.stdout)
        errors = [Error(**row) for row in payload["errors"]]
        warnings_out = payload.get("warnings", [])
    except (ValueError, KeyError, TypeError):
        errors, warnings_out = [], []
    if run.returncode != 0:
        return [_child_dead()], []
    return errors, warnings_out


def _child_main(root, profile: str | None, only: str | None,
                base: str | None) -> None:
    """Answer one plain report as JSON on stdout, errors and warnings."""
    outcome = check_outcome(root, profile=profile, only=only, base=base)
    print(json.dumps({"errors": [asdict(error) for error in outcome.errors],
                      "warnings": outcome.warnings}))


def lekalo14_check(root, profile: str | None = None, only: str | None = None) -> list[str]:
    """One function for the tests: every error as one complete error string."""
    root = Path(root).resolve()
    errors, warnings_out = _report_child(root, profile, only, None)
    for message in warnings_out:
        warnings.warn(message, stacklevel=2)
    return [str(error) for error in errors]
