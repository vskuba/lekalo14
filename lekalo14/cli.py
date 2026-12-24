"""The three commands: init, check and map."""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

from dataclasses import dataclass

from .config import Fault, config_read
from .files import (Cache, _contentless_paths, _owner, assign, git_run,
                    list_files, matching_patterns)
from .ratchet import _count, _short_ref
from .report import (Stats, _fault_entry, check_system_config, fault_value,
                     lekalo14_report)

@dataclass
class Lock:
    """What the second line and the LOST block say about the base."""

    result: object
    stopped: bool
    permitted: bool
    provided: str | None
    unreadable: bool = False


def main(argv=None) -> int:
    """Run one command and return its exit code."""
    parser = argparse.ArgumentParser(prog="lekalo14")
    sub = parser.add_subparsers(dest="command")
    check = sub.add_parser("check")
    check.add_argument("root", nargs="?", default=".")
    check.add_argument("--profile", choices=["soft", "strict"], default=None)
    check.add_argument("--only", choices=["files", "structure", "patterns"])
    check.add_argument("--changed", action="store_true")
    check.add_argument("--time", action="store_true")
    check.add_argument("--base", metavar="REF")
    check.add_argument("--pay", action="store_true")
    init_parser = sub.add_parser("init")
    init_parser.add_argument("root", nargs="?", default=".")
    init_parser.add_argument("--upgrade", action="store_true")
    map_parser = sub.add_parser("map")
    map_parser.add_argument("path", nargs="?")
    args = parser.parse_args(argv)
    if args.command == "map":
        if args.path and Path(args.path).is_dir():
            return _map(Path(args.path), None)
        return _map(Path("."), args.path)
    root = Path(args.root)
    if args.command == "init":
        return _init(root, upgrade=args.upgrade)
    return _check(root, args)


def _check(root: Path, args) -> int:
    if args.pay:
        _pay(root)
    cache = Cache()
    start = time.perf_counter()
    phase1_start = time.perf_counter()
    config, phase_errors = _load_phase(root, cache)
    phase1_end = time.perf_counter()
    profile = args.profile or (config.profile if config is not None else "soft")
    if phase_errors:
        visible = _phase_faults(phase_errors, profile)
        if visible:
            _not_checked(visible, ".lekalo14/", cache, phase1_start, phase1_end,
                         bool(getattr(args, "time", False)))
            return 1
    listing = list_files(root)
    names, expected, git_fault = listing
    gitlinks = getattr(listing, "gitlinks", None) or []
    if git_fault is not None:
        _not_checked([git_fault], ".", cache, phase1_start, phase1_end,
                     bool(getattr(args, "time", False)))
        return 1
    stats = Stats()
    faults = lekalo14_report(root, config=config, profile="strict", only=args.only,
                             cache=cache, names=names, ratchet=False, stats=stats,
                             expected=expected, gitlinks=gitlinks)
    soft, faults = _soft_split(faults, profile, config)
    lock = None
    if not args.only:
        from .ratchet import list_checks, ratchet_result
        result = ratchet_result(root, args.base, config=config, names=names, cache=cache)
        if result.after == 0:
            result.after = len(list_checks(
                config, names, without_content=_contentless_paths(root, names, cache)))
        if result.ref is None and args.base is not None:
            result.ref = args.base
        faults.extend(_result_faults(result, args.base))
        faults, lock = _ratchet_answer(result, faults, args.base)
        if args.base is not None and config is not None:
            note = _deploy_watch_note(config)
            if note and note not in result.notes:
                result.notes.append(note)
    if args.changed:
        faults = _changed_only(root, faults)
    end = time.perf_counter()
    return _finish_check(faults, soft, profile, lock, args, stats, start, end,
                         cache, phase1_start, phase1_end)


def _deploy_watch_note(config) -> str | None:
    """The note when no pattern asks the code to keep the lekalo14 command."""
    import re
    for pattern in config.patterns.values():
        for req in pattern.get("requirements", []):
            if req.get("place") not in ("code", "anywhere") or req.get("never"):
                continue
            if re.search(r"\blekalo14 check\b", req["gap"].raw):
                return None
    return ("no pattern watches the file that starts lekalo14; an example stands "
            "at the end of .lekalo14/patterns.yaml")


def _finish_check(faults: list[Fault], soft: list[Fault], profile: str, lock,
                  args, stats: Stats, start: float, end: float, cache: Cache,
                  phase1_start: float, phase1_end: float) -> int:
    """Print statistics, faults and the lock, and return the check exit code."""
    if profile == "soft":
        soft.extend(f for f in faults if f.soft and f not in soft)
        faults = [f for f in faults if not f.soft]
    head = _first_line(faults, stats, start, end)
    if lock is not None:
        head += "\n" + _lock_line(lock, args.base is not None)
        for note in lock.result.notes:
            head += f"\nnote      {note}"
        for name, count, empty in lock.result.new_patterns:
            tail = ", demands nothing" if empty else ""
            head += f"\nnote      new pattern {name}: {_count(count, 'file')}{tail}"
    if getattr(args, "time", False):
        head += "\n" + "\n".join(_time_lines(cache, phase1_start, phase1_end, end))
    if lock is not None and lock.provided and not lock.result.losses and not lock.unreadable:
        head += f"\nnote      {lock.provided} has no loss to consent to"
    parts = [head]
    if faults or soft:
        lines = [str(fault) for fault in faults]
        lines += [f"warning: {fault}" for fault in soft]
        parts.append("\n".join(lines))
    block = _lock_block(lock) if lock is not None else ""
    if block:
        parts.append(block)
    print("\n\n".join(parts))
    if lock is not None and lock.stopped and (lock.result.losses or lock.unreadable) \
            and not lock.permitted:
        return 1
    return 1 if faults else 0


def _first_line(faults: list[Fault], stats: Stats, start: float, end: float) -> str:
    """The statistics line: what was judged and how long it took."""
    seconds = f"{end - start:.1f} s"
    counts = (f"{_count(stats.files, 'file')}, {_count(stats.patterns, 'pattern')}, "
              f"{_count(stats.validators, 'validator')}, {seconds}")
    if not faults:
        return f"{'OK':<8}{counts}"
    files = len({fault.file for fault in faults})
    noun = "file" if files == 1 else "files"
    return f"{'FAULTS':<8}{len(faults)} in {files} {noun}; {counts}"


def _not_checked(faults: list[Fault], place: str, cache: Cache, phase1_start: float,
                 phase1_end: float, time_on: bool) -> None:
    """The files were not checked: one line, the time, then the faults."""
    head = f"FAULTS  {len(faults)} in {place}; the files were not checked"
    if time_on:
        head += "\n" + "\n".join(_time_lines(cache, phase1_start, phase1_end, phase1_end))
    print("\n\n".join([head, "\n".join(str(fault) for fault in faults)]))


def _load_phase(root: Path, cache: Cache):
    """Read config and run phase one against the project's .lekalo14 only."""
    config, config_errors = config_read(root, cache)
    phase_errors = list(config_errors)
    if config is not None:
        phase_errors = check_system_config(root, config, cache) + phase_errors
    return config, phase_errors


def _phase_faults(phase_errors: list[Fault], profile: str) -> list[Fault]:
    """The phase-one faults visible under one profile, in stable order."""
    faults = [e for e in phase_errors if profile == "strict" or not e.soft]
    return sorted(faults, key=lambda f: (f.file, f.line, f.name, f.expected))


def _soft_split(faults: list[Fault], profile: str, config):
    """Separate soft warnings from the faults the chosen profile reports."""
    if profile != "soft":
        return [], faults
    soft = [f for f in faults if f.soft]
    kept = [f for f in faults if not f.soft and not _forgiven_by_debt(f, config)]
    return soft, kept


def _result_faults(result, base: str | None) -> list[Fault]:
    """The ratchet faults that belong in the main list for this base."""
    if base is None and result.status in ("lost", "unreadable-base"):
        return []
    faults = list(result.faults)
    for fault in faults:
        fault.category = "patterns"
    return faults


def _time_lines(cache: Cache, phase1_start: float, phase1_end: float,
                end: float) -> list[str]:
    """Phase times and the three slowest validator children, when --time is asked."""
    lines = [f"time: phase 1 {(phase1_end - phase1_start) * 1000:.1f} ms",
             f"time: phase 2 {(end - phase1_end) * 1000:.1f} ms"]
    for name, ms in sorted(cache.timings, key=lambda item: item[1], reverse=True)[:3]:
        lines.append(f"time: validator {name} {ms:.1f} ms")
    return lines


def _forgiven_by_debt(fault: Fault, config) -> bool:
    """Whether soft debt forgives exactly this fault."""
    if getattr(fault, "system", False):
        return False
    _name, entry = _fault_entry(config.debt.get(fault.file, {}), fault.name)
    return entry is not None and entry[0] == fault_value(fault)


def _ratchet_answer(result, faults, base):
    """Apply one ratchet result: drop its faults and shape the Lock for printing."""
    from .ratchet import consent_matches, consent_value
    provided = consent_value(os.environ.get("LEKALO14_CONSENT"))
    stopped = base is not None
    if result.losses:
        faults = [f for f in faults if f.name not in ("ratchet", "permission")]
        return faults, Lock(result, stopped, consent_matches(result, provided), provided)
    if result.status == "unreadable-base":
        faults = [f for f in faults if f.name not in ("ratchet", "permission")]
        return faults, Lock(result, stopped, stopped and consent_matches(result, provided),
                            provided, unreadable=True)
    return faults, Lock(result, stopped, False, provided)


def _lock_line(lock: Lock, explicit: bool) -> str:
    """The second line: the rules, what is lost, what it was compared with."""
    result = lock.result
    rules = _count(result.after, "rule")
    if result.status in ("no-history", "first"):
        return f"{'lock':<8}{rules}, no earlier rules: nothing to compare with"
    if (result.losses or lock.unreadable) and not lock.permitted:
        count = len(result.losses) if result.losses else 1
        word = "the deploy is stopped" if lock.stopped else "the deploy will not pass"
        return f"{'lock':<8}{rules}, {count} LOST: {word}"
    if lock.permitted and result.losses:
        permitted = len(result.losses)
    elif lock.permitted and lock.unreadable:
        permitted = 1
    else:
        permitted = 0
    middle = f"0 lost, {permitted} permitted" if permitted else "0 lost"
    return (f"{'lock':<8}{rules}, {middle}, {result.added} added "
            f"{_since(result, explicit)}")


def _since(result, explicit: bool) -> str:
    """What the lock compared with, as one short phrase."""
    if explicit:
        return f"since the last deploy ({_short_ref(result.ref)})"
    ref = result.ref or ""
    if len(ref) == 40 and all(char in "0123456789abcdef" for char in ref):
        return f"since {_short_ref(ref)}"
    return f"since {ref}"


def _lock_block(lock: Lock) -> str:
    """The last part: the LOST or permitted block, or nothing when the lock is fine."""
    result = lock.result
    if lock.permitted and result.losses:
        lines = [f"permitted  {loss.detail}" for loss in result.losses]
        lines.append(f"{'':>11}with the permission code {result.code}")
        return "\n".join(lines)
    if lock.permitted and lock.unreadable:
        lines = [f"permitted  the earlier description at {_short_ref(result.ref)} cannot be read"]
        lines.append(f"{'':>11}with the permission code {result.code}")
        return "\n".join(lines)
    if result.losses and not lock.permitted:
        lines = [f"LOST    {loss.detail}" for loss in result.losses]
        lines.extend(_lock_ways(lock, "Put it back."))
        return "\n".join(lines)
    if lock.unreadable and not lock.permitted:
        reason = result.faults[0].expected if result.faults else "the description is missing"
        lines = [f"LOST    the earlier description at {_short_ref(result.ref)} cannot be read: {reason}"]
        lines.extend(_lock_ways(lock, "Fix the earlier description on the base branch."))
        return "\n".join(lines)
    return ""


def _lock_ways(lock: Lock, first_way: str) -> list[str]:
    """The two ways out of the LOST block, the given code, and the sentence that stays."""
    lines = []
    if lock.provided:
        lines.append(f"        You gave {lock.provided}; this change needs {lock.result.code}.")
    lines.append(f"        1. {first_way}")
    lines.append(f"        2. Or ask a person for the permission code {lock.result.code}.")
    if not lock.stopped:
        lines.append(f"        This check compared with {_short_ref(lock.result.ref)}; "
                     "the deploy decides by its own base.")
    lines.append("        The code is for exactly these rules: any later change of "
                 ".lekalo14/ needs a new one.")
    return lines


def _changed_only(root: Path, faults: list[Fault]) -> list[Fault]:
    names, _expected, git_fault = list_files(root)
    if git_fault is not None:
        return faults
    try:
        diff = git_run(root, "diff", "--name-only", "-z", "HEAD", "--")
        untracked = git_run(root, "ls-files", "-z", "--others", "--exclude-standard", "--")
        if diff.returncode != 0:
            return faults
    except OSError:
        return faults
    changed = {os.fsdecode(p) for p in diff.stdout.split(b"\0") if p}
    changed |= {os.fsdecode(p) for p in untracked.stdout.split(b"\0") if p}
    if any(path.startswith(".lekalo14/") for path in changed):
        return faults
    return [f for f in faults if f.file in changed or f.category == "patterns"]


def _pay(root: Path) -> None:
    """Shrink debt.yaml to what still stands, never growing it."""
    config, errors = config_read(root)
    if errors or config is None or not config.debt:
        return
    names, _expected, _fault = list_files(root)
    infos, _own = assign(root, names, config)
    from .judge import judge_requirements
    req_faults, _hits, _asked = judge_requirements(root, infos, config)
    standing = {(f.file, f.name, fault_value(f)) for f in req_faults}
    new_debt: dict[str, dict[str, str]] = {}
    for file, entries in sorted(config.debt.items()):
        for name, (value, _line) in sorted(entries.items()):
            if (file, name, value) in standing:
                new_debt.setdefault(file, {})[name] = value
    path = config.folder / "debt.yaml"
    if new_debt:
        import yaml
        path.write_text(yaml.safe_dump(new_debt, sort_keys=True), encoding="utf-8")
    elif path.exists():
        path.unlink()


def _init(root: Path, upgrade: bool = False) -> int:
    """Write the folder, or only propose when it already has patterns."""
    if (root / ".lekalo14" / "project.yaml").is_file():
        return _init_existing(root, upgrade)
    files = _propose_files(root)
    check_errors = _probe_files(files)
    if check_errors:
        for fault in check_errors:
            print(fault)
        return 1
    written = _write_files(root, files)
    config, errors = config_read(root)
    if errors or config is None:
        for fault in errors:
            print(fault)
        return 1
    names, _expected, _fault = list_files(root)
    cache = Cache()
    infos, _own = assign(root, names, config, cache)
    faults = lekalo14_report(root, profile="soft")
    debt = _debt_map(faults)
    if debt:
        _write_debt(root, debt)
        written.append(".lekalo14/debt.yaml")
        config, errors = config_read(root)
        if errors or config is None:
            for fault in errors:
                print(fault)
            return 1
    _init_summary(config, infos, written, debt)
    return 0


def _init_existing(root: Path, upgrade: bool) -> int:
    """The project already has a description: upgrade, check or show owners."""
    if upgrade:
        config, errors = config_read(root)
        if errors:
            for fault in errors:
                print(fault)
            return 1
        print("the newest format is in use")
        return 0
    config, errors = config_read(root)
    if errors or config is None:
        for fault in errors:
            print(fault)
        return 1
    names, _expected, _fault = list_files(root)
    infos, _own = assign(root, names, config)
    for info in infos:
        if info.owner is None:
            print(f"no pattern for {info.path}")
    return 0


def _propose_files(root: Path) -> dict[str, str]:
    """Propose the files, or the starter folder until propose.py arrives."""
    try:
        from .propose import propose_files
        return propose_files(root)
    except ImportError:
        print("propose.py has not arrived yet: the folder is written, "
              "the patterns come by hand for now")
        return _starter_files()


def _probe_files(files: dict[str, str]) -> list[Fault]:
    """Check the proposed folder in a temporary project before writing it."""
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        probe = Path(tmp) / "proj"
        probe.mkdir()
        for rel, text in sorted(files.items()):
            if not rel.startswith(".lekalo14/"):
                continue
            target = probe / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        _config, check_errors = config_read(probe)
    return check_errors


def _write_files(root: Path, files: dict[str, str]) -> list[str]:
    """Write the proposed files that do not exist yet and name them."""
    written = []
    for rel, text in sorted(files.items()):
        target = root / rel
        if target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        written.append(rel)
    return written


def _debt_map(faults: list[Fault]) -> dict[str, dict[str, str]]:
    """Collect the old faults by file and name for debt.yaml."""
    debt: dict[str, dict[str, str]] = {}
    for fault in faults:
        debt.setdefault(fault.file, {})[fault.name] = fault_value(fault)
    return debt


def _write_debt(root: Path, debt: dict[str, dict[str, str]]) -> None:
    """Write the old faults into debt.yaml."""
    import yaml
    (root / ".lekalo14" / "debt.yaml").write_text(
        yaml.safe_dump(debt, sort_keys=True), encoding="utf-8")


def _init_summary(config, infos, written: list[str], debt: dict) -> None:
    """Print what init wrote and what waits for a person."""
    patterns = sum(1 for name, pattern in config.patterns.items()
                   if not pattern.get("builtin"))
    covered = sum(1 for info in infos
                  if info.owner and not config.patterns[info.owner].get("builtin"))
    print(f"wrote: {', '.join(written) if written else 'nothing'}")
    print(f"patterns: {patterns}, files: {covered}")
    print(f"debt: {sum(len(entries) for entries in debt.values())} old fault(s)")
    print(f"TODO: {len(config.todo_faults)} wait for a person")
    print("next: answer the TODO descriptions, then run lekalo14 check")


def _starter_files() -> dict[str, str]:
    """Until propose.py arrives: the folder, no patterns yet."""
    return {".lekalo14/project.yaml": "format: 1\n"}


def _fit100(line: str) -> str:
    """One line, at most 100 characters: the description is cut, never wrapped."""
    return line if len(line) <= 100 else line[:99] + "…"


def _place_only(pattern: dict) -> bool:
    """Whether a pattern checks the place only: no lines and no validators."""
    return not pattern.get("requirements") and not pattern.get("validators")


def _map_owners(info, config) -> list[str]:
    """The patterns map counts for one file; single-project files keep the old owner."""
    projects = [name for name, _captures in info.matches
                if not config.patterns.get(name, {}).get("builtin")]
    if len(projects) > 1:
        return projects
    return [info.owner] if info.owner else []


def _map(root: Path, path: str | None) -> int:
    config, errors = config_read(root)
    if errors or config is None:
        for fault in errors:
            print(fault)
        return 1
    names, _expected, _fault = list_files(root)
    infos, _own = assign(root, names, config)
    if path:
        rel = path
        if Path(path).is_absolute():
            try:
                rel = Path(path).resolve().relative_to(root.resolve()).as_posix()
            except ValueError:
                pass
        matches = matching_patterns(rel, config)
        if not matches:
            print(f"no pattern for {path}")
            return 1
        project = [name for name, pattern, _captures in matches
                   if not pattern.get("builtin")]
        demanding = [name for name, pattern, _captures in matches
                     if pattern.get("requirements") or pattern.get("validators")]
        if len(project) <= 1 and len(demanding) <= 1:
            owner, _captures, _competing = _owner(rel, config)
            print(f"{path} -> {owner}")
            _describe_pattern(config.patterns[owner], rel)
            return 0
        names_of = [name for name, _pattern, _captures in matches]
        print(f"{path} -> {', '.join(names_of)}")
        total = 0
        for name, pattern, _captures in matches:
            _describe_pattern_named(name, pattern, rel)
            total += len(pattern.get("requirements", [])) + len(pattern.get("validators", []))
        print(_fit100(f"demands: {total}"))
        return 0
    for name, pattern in sorted(config.patterns.items()):
        count = sum(1 for info in infos if name in _map_owners(info, config))
        description = " ".join(str(pattern.get("description", "")).split())
        place = " place" if _place_only(pattern) else ""
        print(_fit100(f"{name}: files={count}{place} description={description}"))
    _map_unused(root, config)
    print("hint: lekalo14 map <path> says which pattern a path belongs to")
    return 0


def _map_unused(root: Path, config) -> None:
    """Show unused validators and helpers, and which validators use each helper."""
    used = set()
    for pattern in config.patterns.values():
        used.update(ask["name"] for ask in pattern.get("validators", []))
    validators = []
    vfolder = root / ".lekalo14" / "validators"
    if vfolder.is_dir():
        validators = sorted(path.stem for path in vfolder.glob("*.py"))
    from .modules import helper_users
    for name in validators:
        if name not in used:
            print(f"unused validator: {name}")
    hfolder = root / ".lekalo14" / "helpers"
    if hfolder.is_dir():
        for path in sorted(hfolder.glob("*.py")):
            users = helper_users(root, path.stem, validators)
            if users:
                print(f"helper {path.stem}: used by {', '.join(users)}")
            else:
                print(f"unused helper: {path.stem}")


def _shown_ask(ask: dict) -> str:
    """One validator ask for map: its name, and its settings when it has any."""
    if not ask["settings"]:
        return ask["name"]
    settings = ", ".join(f"{key}={value}" for key, value in sorted(ask["settings"].items()))
    return f"{ask['name']} ({settings})"


def _describe_pattern_named(name: str, pattern: dict, rel: str) -> None:
    """One pattern of a file that several patterns judge, with its own name."""
    names = next(found for found in (gap.match(rel) for gap in pattern["files"])
                 if found is not None)
    description = " ".join(str(pattern.get("description", "")).split())
    print(_fit100(f"pattern {name}: description: {description}"))
    for requirement in pattern.get("requirements", []):
        kind = "not_contain" if requirement["never"] else "contain"
        raw = requirement["gap"].raw
        try:
            shown = requirement["gap"].fill(names) or raw
        except Exception:  # noqa: BLE001
            shown = raw
        print(_fit100(f"{name}: {requirement['place']}: {kind} {shown}"))
    if pattern.get("validators"):
        print(_fit100(f"{name}: validators: "
                      f"{', '.join(_shown_ask(ask) for ask in pattern['validators'])}"))
    if _place_only(pattern):
        print(_fit100(f"{name}: place only"))


def _describe_pattern(pattern: dict, rel: str) -> None:
    """What the file must have: lines, forbidden lines and validators."""
    names = next(found for found in (gap.match(rel) for gap in pattern["files"])
                 if found is not None)
    description = " ".join(str(pattern.get("description", "")).split())
    print(_fit100(f"description: {description}"))
    for requirement in pattern.get("requirements", []):
        kind = "not_contain" if requirement["never"] else "contain"
        raw = requirement["gap"].raw
        try:
            shown = requirement["gap"].fill(names) or raw
        except Exception:  # noqa: BLE001
            shown = raw
        print(_fit100(f"{requirement['place']}: {kind} {shown}"))
    if pattern.get("validators"):
        print(_fit100(f"validators: {', '.join(_shown_ask(ask) for ask in pattern['validators'])}"))
    if _place_only(pattern):
        print("place only")


