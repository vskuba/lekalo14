"""The whole order: config, files, requirements and validators, leftovers — one answer."""
from __future__ import annotations

import warnings
from pathlib import Path

from dataclasses import dataclass

from .config import Config, Fault, config_read
from .files import (Cache, FileInfo, _is_ignored, assign, list_files,
                    matching_patterns)
from .view import cache_text


@dataclass
class Stats:
    """What one report judged: files, patterns that own a file, validators asked."""

    files: int = 0
    patterns: int = 0
    validators: int = 0


def lekalo14_report(root, config: Config | None = None, profile: str | None = None,
                    only: str | None = None, base: str | None = None,
                    cache: Cache | None = None, names: list[str] | None = None,
                    ratchet: bool = True, stats: Stats | None = None,
                    expected: list[str] | None = None,
                    gitlinks: list[str] | None = None) -> list[Fault]:
    """Report every fault of a project, in the order of the contract."""
    root = Path(root)
    cache = cache or Cache()
    config, errors = _report_config(root, config, profile, cache)
    if errors:
        return errors
    if config is None:
        return []
    profile = profile or config.profile
    if names is None:
        listing = list_files(root)
        names, expected, git_fault = listing
        if git_fault is not None:
            return [git_fault]
        if gitlinks is None:
            gitlinks = getattr(listing, "gitlinks", None)
    if getattr(config, "system_only", False):
        names = [name for name in names if name.startswith(".lekalo14/")]
    faults = _report_own(root, names, config, profile, cache, stats, expected,
                         gitlinks or [])
    if not only and ratchet:
        faults = _report_ratchet(root, base, config, names, cache, faults)
    for fault in faults:
        if fault.category not in ("files", "structure"):
            fault.category = "patterns"
    if only:
        faults = [f for f in faults if f.category in _only_categories(only)]
    if profile == "soft":
        faults = [f for f in faults if not f.soft]
    return _sorted(faults)


def _report_config(root: Path, config: Config | None, profile: str | None,
                   cache: Cache):
    """Read config and phase one only when the caller has not already done it."""
    if config is not None:
        return config, []
    config, errors = config_read(root, cache)
    if config is not None:
        errors = check_system_config(root, config, cache) + errors
    if (profile or "soft") == "soft":
        errors = [e for e in errors if not e.soft]
    return config, _sorted(errors)


def _report_own(root: Path, names: list[str], config: Config, profile: str,
                cache: Cache, stats: Stats | None = None,
                expected: list[str] | None = None,
                gitlinks: list[str] | None = None) -> list[Fault]:
    """Ownership, requirements, exceptions and debt for every file."""
    from .judge import judge_requirements
    infos, own_faults = assign(root, names, config, cache, gitlinks or [])
    for fault in own_faults:
        fault.category = "files"
    own_faults.extend(_judged_mismatch(
        names if expected is None else expected, infos, config))
    req_faults, _hits, asked = judge_requirements(root, infos, config, cache)
    for fault in req_faults:
        fault.category = "structure"
    if stats is not None:
        stats.files = len(infos)
        stats.patterns = len({info.owner for info in infos
                              if info.owner and not config.patterns[info.owner].get("builtin")})
        stats.validators = len(asked)
    faults = own_faults + req_faults + list(config.todo_faults)
    faults = _apply_exceptions(faults, config)
    faults, _paid = _apply_debt(faults, config, profile)
    return faults


def _judged_mismatch(names: list[str], infos: list[FileInfo],
                     config: Config) -> list[Fault]:
    """A file git knows but the check did not judge: a fault of the check itself."""
    expected = [rel for rel in names if not _is_ignored(rel, config)]
    judged = [info.path for info in infos if not _is_ignored(info.path, config)]
    if len(expected) == len(judged) and set(expected) == set(judged):
        return []
    return [Fault(".lekalo14", 1, "check",
                  f"every file git knows judged ({len(expected)} files, judged {len(judged)})",
                  "fix lekalo14: it skipped files")]


def _report_ratchet(root: Path, base: str | None, config: Config, names: list[str],
                    cache: Cache, faults: list[Fault]) -> list[Fault]:
    """Add the ratchet faults when the check is comparing descriptions."""
    from .ratchet import ratchet_result
    result = ratchet_result(root, base, config=config, names=names, cache=cache)
    if base is None and result.status in ("lost", "unreadable-base"):
        result.faults = []
    for fault in result.faults:
        fault.category = "patterns"
    return faults + result.faults

def check_system_config(root: Path, config: Config,
                        cache: Cache | None = None) -> list[Fault]:
    """Phase one: the system patterns check only the project's .lekalo14 folder."""
    folder = config.folder
    if not folder.is_dir():
        return []
    names = sorted(path.relative_to(root).as_posix()
                   for path in folder.rglob("*") if path.is_file())
    cache = cache or Cache()
    from .judge import judge_requirements
    infos: list[FileInfo] = []
    faults: list[Fault] = []
    for rel in names:
        text, read_fault = cache_text(cache, root, rel)
        info = FileInfo(path=rel, text=text, read_fault=read_fault)
        matches = matching_patterns(rel, config, include_project=False)
        info.matches = [(name, captures) for name, _pattern, captures in matches]
        if matches:
            info.owner, info.captures = matches[0][0], matches[0][2]
        else:
            info.owner = None
            faults.append(_system_name_fault(rel))
        if read_fault is not None:
            faults.append(read_fault)
        infos.append(info)
    judged, _hits, _asked = judge_requirements(root, infos, config, cache)
    for fault in judged:
        fault.system = True
    faults.extend(judged)
    return faults


def _system_name_fault(rel: str) -> Fault:
    """The name a file in .lekalo14 must have, by the system pattern that owns it."""
    if rel.startswith(".lekalo14/validators/"):
        return Fault(rel, 1, "files",
                     "a validator is .lekalo14/validators/{subject}_{check}.py, two words or more",
                     "name it, for example search_names.py")
    if rel.startswith(".lekalo14/helpers/"):
        return Fault(rel, 1, "files",
                     "a helper is .lekalo14/helpers/{subject}_{what}.py, two words or more",
                     "name it, for example line_limit.py")
    return Fault(rel, 1, "files",
                 "a file the system patterns name", "name it as the system pattern says")


def _only_categories(only: str) -> set[str]:
    return {"files": {"files"}, "structure": {"structure"},
            "patterns": {"patterns"}}.get(only, {"files", "structure", "patterns"})


def _sorted(faults: list[Fault]) -> list[Fault]:
    return sorted(faults, key=lambda f: (f.file, f.line, f.name, f.expected))


def _apply_exceptions(faults: list[Fault], config: Config) -> list[Fault]:
    """Exceptions take faults away, one per file and fault name; unused ones error."""
    kept: list[Fault] = []
    used: set[tuple[str, str]] = set()
    for fault in faults:
        if not getattr(fault, "system", False) and fault.name in config.exceptions.get(fault.file, {}):
            used.add((fault.file, fault.name))
            continue
        kept.append(fault)
    for file, entries in config.exceptions.items():
        if file.startswith(".lekalo14/"):
            continue
        for name, (_why, line) in entries.items():
            if (file, name) not in used:
                kept.append(Fault(file, line, name, "an exception that is needed",
                                  "drop it, or make the fault stand again"))
    return kept


def fault_value(fault: Fault) -> str:
    """What debt records for one fault: its detail, else what the fault expected."""
    return fault.detail or fault.expected


def _apply_debt(faults: list[Fault], config: Config, profile: str):
    """Old debt forgives the exact fault it names; a paid entry stays as an error."""
    kept: list[Fault] = []
    used: set[tuple[str, str, str]] = set()
    for fault in faults:
        entry = config.debt.get(fault.file, {}).get(fault.name)
        if not getattr(fault, "system", False) and entry is not None \
                and entry[0] == fault_value(fault):
            used.add((fault.file, fault.name, fault_value(fault)))
            if profile == "soft":
                continue
        kept.append(fault)
    for file, entries in config.debt.items():
        if file.startswith(".lekalo14/"):
            continue
        for name, (value, line) in entries.items():
            if (file, name, value) not in used:
                kept.append(Fault(file, line, name,
                                  f"the fault {value!r} is paid",
                                  "run lekalo14 check --pay"))
    return kept, None


def lekalo14_check(root, profile: str | None = None, only: str | None = None) -> list[str]:
    """One function for the tests: every fault as one complete error string."""
    faults = lekalo14_report(root, profile=profile, only=only)
    if not only:
        from .ratchet import ratchet_result, unreadable_warning, warning_text
        result = ratchet_result(root)
        if result.status == "lost":
            warnings.warn(warning_text(result, may_differ=True), stacklevel=2)
        elif result.status == "unreadable-base":
            warnings.warn(unreadable_warning(result), stacklevel=2)
    return [str(fault) for fault in faults]
