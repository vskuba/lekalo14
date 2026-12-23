"""The whole order: config, files, requirements, links, leftovers — one answer."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

from .config import Config, Fault, config_read
from .files import assign, list_files
from .judge import judge_requirements
from .links import judge_links


def lekalo14_report(root, config: Config | None = None, profile: str = "soft",
                    only: str | None = None) -> list[Fault]:
    """Report every fault of a project, in the order of § 2.6."""
    root = Path(root)
    if config is None:
        config, errors = config_read(root)
        if errors:
            return _sorted(errors)
        if config is None:
            return _sorted(errors)
    names, git_fault = list_files(root)
    if git_fault is not None:
        return [git_fault]
    infos, own_faults = assign(root, names, config)
    for fault in own_faults:
        fault.category = "files"
    req_faults, hits = judge_requirements(root, infos, config)
    for fault in req_faults:
        fault.category = "structure"
    link_faults, hit_links, _targeted = judge_links(root, infos, config, names)
    for fault in link_faults:
        fault.category = "links"
    faults = own_faults + req_faults + link_faults
    faults = _apply_exceptions(faults, config)
    faults, _ = _apply_debt(faults, config, profile)
    faults.extend(_leftovers(config, infos, hits, hit_links))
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


def _apply_debt(faults: list[Fault], config: Config, profile: str):
    """Old debt is forgiven in soft, up to its count; paid entries stay as errors."""
    counts = Counter((f.file, f.name) for f in faults)
    kept: list[Fault] = []
    seen: Counter = Counter()
    for fault in faults:
        key = (fault.file, fault.name)
        entry = config.debt.get(fault.file, {}).get(fault.name)
        if profile == "soft" and entry is not None:
            seen[key] += 1
            if seen[key] <= entry[0]:
                continue
        kept.append(fault)
    for file, entries in config.debt.items():
        for name, (count, line) in entries.items():
            if count > counts.get((file, name), 0):
                kept.append(Fault(file, line, name,
                                  f"{count - counts.get((file, name), 0)} paid fault(s) of {count}",
                                  "run lekalo14 check --pay"))
    return kept, counts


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
