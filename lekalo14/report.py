"""The whole order: config, files, requirements, links, leftovers — one answer."""
from __future__ import annotations

from pathlib import Path

from .config import Config, Fault, config_read
from .files import Cache, assign, list_files
from .judge import judge_requirements, judge_uses
from .links import judge_links, judge_type_links
from .ratchet import ratchet


def lekalo14_report(root, config: Config | None = None, profile: str = "soft",
                    only: str | None = None, base: str | None = None,
                    cache: Cache | None = None) -> list[Fault]:
    """Report every fault of a project, in the order of § 2.6."""
    root = Path(root)
    if config is None:
        config, errors = config_read(root)
        if errors:
            if profile == "soft":
                errors = [e for e in errors if not e.soft]
            return _sorted(errors)
        if config is None:
            return _sorted(errors)
    names, git_fault = list_files(root)
    if git_fault is not None:
        return [git_fault]
    cache = cache or Cache()
    infos, own_faults = assign(root, names, config, cache)
    for fault in own_faults:
        fault.category = "files"
    req_faults, hits = judge_requirements(root, infos, config, cache)
    for fault in req_faults:
        fault.category = "structure"
    uses_faults = judge_uses(root, infos, config, cache)
    for fault in uses_faults:
        fault.category = "links"
    link_faults, hit_links, _targeted = judge_links(root, infos, config, names, cache)
    link_faults.extend(judge_type_links(root, infos, config, names, cache))
    for fault in link_faults:
        fault.category = "links"
    faults = own_faults + req_faults + uses_faults + link_faults + list(config.todo_faults)
    faults = _apply_exceptions(faults, config)
    faults.extend(_leftovers(config, infos, hits, hit_links))
    faults, _paid = _apply_debt(faults, config, profile)
    if not only:
        lost = ratchet(root, base)
        if lost is None:
            faults.append(Fault(".lekalo14", 1, "ratchet",
                                "a git history to compare against",
                                "commit something, then check again", soft=True))
        else:
            for fault in lost:
                fault.category = "patterns"
            faults.extend(lost)
    for fault in faults:
        if fault.category not in ("files", "structure", "links"):
            fault.category = "patterns"
    if only:
        faults = [f for f in faults if f.category in _only_categories(only)]
    if profile == "soft":
        faults = [f for f in faults if not f.soft]
    return _sorted(faults)


def _only_categories(only: str) -> set[str]:
    return {"files": {"files", "patterns"}, "structure": {"structure", "patterns"},
            "links": {"links", "patterns"}, "patterns": {"patterns"}}.get(only, {"files", "structure", "links", "patterns"})


def _sorted(faults: list[Fault]) -> list[Fault]:
    return sorted(faults, key=lambda f: (f.file, f.line, f.name, f.expected))


def _apply_exceptions(faults: list[Fault], config: Config) -> list[Fault]:
    """Exceptions take faults away, one per file and fault name; unused ones error."""
    kept: list[Fault] = []
    used: set[tuple[str, str]] = set()
    for fault in faults:
        if fault.name in config.exceptions.get(fault.file, {}):
            used.add((fault.file, fault.name))
            continue
        kept.append(fault)
    for file, entries in config.exceptions.items():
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
        if entry is not None and entry[0] == fault_value(fault):
            used.add((fault.file, fault.name, fault_value(fault)))
            if profile == "soft":
                continue
        kept.append(fault)
    for file, entries in config.debt.items():
        for name, (value, line) in entries.items():
            if (file, name, value) not in used:
                kept.append(Fault(file, line, name,
                                  f"the fault {value!r} is paid",
                                  "run lekalo14 check --pay"))
    return kept, None


def _leftovers(config: Config, infos, hits, hit_links) -> list[Fault]:
    """Step 5: dead lines, dead links, and patterns that own nothing."""
    faults: list[Fault] = []
    owned = {info.owner for info in infos}
    for name, pattern in config.patterns.items():
        if pattern.get("builtin"):
            continue
        if name not in owned:
            faults.append(Fault(pattern["file"], pattern["line"], name,
                                "a file of the pattern", "add a file, or drop the pattern"))
    for index, link in enumerate(config.links):
        if index not in hit_links:
            faults.append(Fault(link["file"], link["line"], f"{link['from']} -> {link['to']}",
                                "a link to a file", "link a file of the pattern"))
    return faults


def lekalo14_check(root, profile: str = "soft", only: str | None = None) -> list[str]:
    """One function for the tests: every fault as one complete error string."""
    return [str(fault) for fault in lekalo14_report(root, profile=profile, only=only)]
