"""The three commands: init, check and map."""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

from .colour import _one_line, say
from .config import Error, config_read
from .design import design_lines, design_tree, grouped
from .files import (Cache, WriteRefused, assign, files_file_remove,
                    files_file_write, git_run, list_files, matching_patterns)
from .ratchet import PUT_BACK, _count, _short_ref
from .report import (Lock, Stats, _error_entry, check_outcome,
                     check_system_config, error_value, lekalo14_report)
from .view import code_files


def main(argv=None) -> int:
    """Run one command and return its exit code."""
    parser = _parser()
    args = parser.parse_args(argv)
    if sys.platform == "win32":
        print("lekalo14: Windows is not supported; use Linux or macOS", file=sys.stderr)
        return 2
    if args.command == "check" and args.only and args.base is not None:
        print("lekalo14 check: --only cannot be combined with --base: "
              "--only would hide the lock", file=sys.stderr)
        return 2
    if args.command == "check" and args.deploy is not None and args.base is None:
        print("lekalo14 check: --deploy needs --base: --deploy only prints the command a "
              "person copies when --base stops the deploy", file=sys.stderr)
        return 2
    if args.command == "map":
        if args.path and Path(args.path).is_dir():
            return _map(Path(args.path).resolve(), None)
        return _map(Path(".").resolve(), args.path)
    root = Path(args.root).resolve()
    if args.command == "init":
        return _init(root, upgrade=args.upgrade)
    return _check(root, args)


def _parser() -> argparse.ArgumentParser:
    """The command line of the package: one place, so tests can read every option."""
    parser = argparse.ArgumentParser(prog="lekalo14")
    sub = parser.add_subparsers(dest="command")
    check = sub.add_parser("check")
    check.add_argument("root", nargs="?", default=".")
    check.add_argument("--profile", choices=["soft", "strict"], default=None)
    check.add_argument("--only", choices=["files", "structure", "patterns"])
    check.add_argument("--changed", action="store_true")
    check.add_argument("--time", action="store_true")
    check.add_argument("--deploy", metavar="COMMAND",
                       help="the deploy command as it was typed, for the line a person copies: --deploy \"$0\"")
    check.add_argument("--base", metavar="REF")
    check.add_argument("--pay", action="store_true")
    init_parser = sub.add_parser("init")
    init_parser.add_argument("root", nargs="?", default=".")
    init_parser.add_argument("--upgrade", action="store_true")
    map_parser = sub.add_parser("map")
    map_parser.add_argument("path", nargs="?")
    return parser


def _check(root: Path, args) -> int:
    if args.pay:
        _pay(root)
    cache = Cache()
    stats = Stats()
    start = time.perf_counter()
    outcome = check_outcome(root, profile=args.profile, only=args.only,
                            base=args.base, cache=cache, stats=stats,
                            changed=args.changed)
    end = time.perf_counter()
    if not outcome.checked:
        _not_checked(outcome.errors, outcome.stop_place, cache,
                     outcome.phase1_start, outcome.phase1_end,
                     bool(getattr(args, "time", False)), args.base is not None)
        return 1
    errors, soft, lock = outcome.errors, outcome.soft, outcome.lock
    if lock is not None:
        errors, lock = _ratchet_answer(lock.result, errors, args.base)
        lock.command = args.deploy
    return _finish_check(errors, soft, outcome.profile, outcome.config, lock, args, stats, start, end,
                         cache, outcome.phase1_start, outcome.phase1_end)


def _finish_check(errors: list[Error], soft: list[Error], profile: str, config, lock,
                  args, stats: Stats, start: float, end: float, cache: Cache,
                  phase1_start: float, phase1_end: float) -> int:
    """Print statistics, errors and the lock, and return the check exit code."""
    if profile == "soft":
        soft.extend(f for f in errors if f.soft and f not in soft)
        errors = [f for f in errors if not f.soft]
    lost = lock is not None and not lock.permitted and (lock.result.losses or lock.unreadable)
    deploy = args.base is not None
    if lost:
        head = _lost_head(lock, errors, stats, start, end)
    elif deploy and errors:
        head = (f"{'STOPPED':<9}the deploy will not pass: {_errors_in(errors)}\n"
                f"{'files':<9}{_counts(stats, start, end)}")
    else:
        head = _first_line(errors, stats, start, end)
        if lock is not None:
            head += "\n" + _lock_line(lock, args.base is not None)
    if getattr(args, "time", False):
        head += "\n" + "\n".join(_time_lines(cache, phase1_start, phase1_end, end))
    parts = [head]
    if errors or soft:
        lines = _to_fix(errors, config, lock, bool(lost)) if deploy and errors \
            else grouped(errors)
        lines += [f"warning: {error}" for error in soft]
        parts.append("\n".join(lines))
    block = _lock_block(lock) if lock is not None else ""
    if block:
        parts.append(block)
    notes = _notes(lock, 9 if lost or deploy and errors else 8, errors) if lock is not None else []
    if notes:
        parts.append("\n".join(notes))
    say("\n\n".join(parts))
    if lost and lock.stopped:
        return 1
    return 1 if errors else 0


def _lost_lines(details: list[str]) -> list[str]:
    """One line for each lost rule; the rules of one design pattern stand under its name."""
    lines, last = [], ""
    for detail in details:
        head, colon, text = detail.partition(": ")
        if not colon or not head.startswith("design pattern "):
            lines.append(f"{'LOST':<9}{detail}")
            continue
        if head != last:
            lines.append(f"{'LOST':<9}{head}:")
        lines.append(f"{'':<13}{text}")
        last = head
    return lines


def _to_fix(errors: list[Error], config, lock: Lock | None, lost: bool) -> list[str]:
    """What stops a deploy in the files, and what to do in each of them."""
    from .change import rule_lines
    from .ratchet import broken_patterns, repair
    many = len({error.file for error in errors}) > 1
    lines = [f"         Fix the {'files' if many else 'file'}:", "",
             *(f"         {line}".rstrip() for line in grouped(errors, lambda one: repair(one, config)))]
    lines += [f"         {line}".rstrip()
              for line in rule_lines(config.root, broken_patterns(errors, config))]
    if lock is not None and lock.provided and not lost:
        lines += ["", f"         The code {lock.provided} does not help here: a code is for the rules, "
                      "a file has to fit them."]
    return lines


def _lost_head(lock: Lock, errors: list[Error], stats: Stats, start: float, end: float) -> str:
    """What happens to the deploy comes first, the statistics of the files second."""
    count = len(lock.result.losses)
    if lock.unreadable:
        why = "the earlier description cannot be read"
    else:
        why = "1 rule is lost" if count == 1 else f"{count} rules are lost"
        if lock.result.change:
            why = f"the rules were changed, {why}"
    word = "STOPPED" if lock.stopped else "WARNING"
    counts = _counts(stats, start, end)
    files = f"{_errors_in(errors)}; {counts}" if errors else f"{counts}: OK"
    return f"{word:<9}the deploy will not pass: {why}\n{'files':<9}{files}"


def _notes(lock: Lock, width: int, errors: list[Error]) -> list[str]:
    """What is worth knowing and stops nothing: the last lines of the output."""
    notes = list(lock.result.notes)
    for name, count, empty in lock.result.new_patterns:
        tail = ", demands nothing" if empty else ""
        notes.append(f"new pattern {name}: {_count(count, 'file')}{tail}")
    if lock.provided and not lock.result.losses and not lock.unreadable and not errors:
        notes.append(f"{lock.provided} has no loss to consent to")
    return [f"{'note':<{width}}{_one_line(note)}" for note in notes]


def _counts(stats: Stats, start: float, end: float) -> str:
    """What was judged and how long it took."""
    return (f"{_count(stats.files, 'file')}, {_count(stats.patterns, 'pattern')}, "
            f"{_count(stats.validators, 'validator')}, {end - start:.1f} s")


def _errors_in(errors: list[Error]) -> str:
    """How many errors stand in how many files."""
    return f"{_count(len(errors), 'error')} in {_count(len({error.file for error in errors}), 'file')}"


def _first_line(errors: list[Error], stats: Stats, start: float, end: float) -> str:
    """The statistics line: what was judged and how long it took."""
    counts = _counts(stats, start, end)
    if not errors:
        return f"{'OK':<8}{counts}"
    files = len({error.file for error in errors})
    noun = "file" if files == 1 else "files"
    return f"{'ERRORS':<8}{len(errors)} in {files} {noun}; {counts}"


def _not_checked(errors: list[Error], place: str, cache: Cache, phase1_start: float,
                 phase1_end: float, time_on: bool, deploy: bool = False) -> None:
    """The files were not checked: one line, the time, then the errors."""
    if deploy:
        head = (f"{'STOPPED':<9}the deploy will not pass: {len(errors)} in {place}; "
                "the files were not checked")
    else:
        head = f"ERRORS  {len(errors)} in {place}; the files were not checked"
    if time_on:
        head += "\n" + "\n".join(_time_lines(cache, phase1_start, phase1_end, phase1_end))
    say("\n\n".join([head, "\n".join(str(error) for error in errors)]))


def _time_lines(cache: Cache, phase1_start: float, phase1_end: float,
                end: float) -> list[str]:
    """Phase times and the three slowest validator children, when --time is asked."""
    lines = [f"time: phase 1 {(phase1_end - phase1_start) * 1000:.1f} ms",
             f"time: phase 2 {(end - phase1_end) * 1000:.1f} ms"]
    for name, ms in sorted(cache.timings, key=lambda item: item[1], reverse=True)[:3]:
        lines.append(f"time: validator {_one_line(str(name))} {ms:.1f} ms")
    return lines


def _ratchet_answer(result, errors, base):
    """Apply one ratchet result: drop its errors and shape the Lock for printing."""
    from .ratchet import consent_matches, consent_value
    provided = consent_value(os.environ.get("LEKALO14_CONSENT"))
    stopped = base is not None
    if result.losses:
        errors = [f for f in errors if f.name not in ("ratchet", "permission")]
        return errors, Lock(result, stopped, consent_matches(result, provided), provided)
    if result.status == "unreadable-base":
        errors = [f for f in errors if f.name not in ("ratchet", "permission")]
        return errors, Lock(result, stopped, stopped and consent_matches(result, provided),
                            provided, unreadable=True)
    return errors, Lock(result, stopped, False, provided)


def _lock_line(lock: Lock, explicit: bool) -> str:
    """The second line: the rules, what is lost, what it was compared with."""
    result = lock.result
    rules = _count(result.after, "rule")
    if result.status in ("no-history", "first"):
        return f"{'lock':<8}{rules}, no earlier rules: nothing to compare with"
    if lock.permitted and result.losses:
        permitted = len(result.losses)
    elif lock.permitted and lock.unreadable:
        permitted = 1
    else:
        permitted = 0
    middle = f"0 lost, {permitted} permitted" if permitted else "0 lost"
    return _one_line(f"{'lock':<8}{rules}, {middle}, {result.added} added "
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
        return "\n".join(_one_line(line) for line in lines)
    if lock.permitted and lock.unreadable:
        lines = [f"permitted  the earlier description at {_short_ref(result.ref)} cannot be read"]
        lines.append(f"{'':>11}with the permission code {result.code}")
        return "\n".join(_one_line(line) for line in lines)
    if result.losses and not lock.permitted:
        lines = _lost_lines([loss.detail for loss in result.losses])
        lines.extend(_lock_ways(lock, PUT_BACK))
        return "\n".join(_one_line(line) for line in lines)
    if lock.unreadable and not lock.permitted:
        reason = result.errors[0].expected if result.errors else "the description is missing"
        lines = [f"{'LOST':<9}the earlier description at {_short_ref(result.ref)} cannot be read: {reason}"]
        lines.extend(_lock_ways(lock, "Fix the earlier description on the base branch."))
        return "\n".join(_one_line(line) for line in lines)
    return ""


def _lock_ways(lock: Lock, first_way: str) -> list[str]:
    """The given code and the two ways out of the LOST block."""
    from .ratchet import _keep_first, ways
    first = _keep_first(lock.result) if first_way == PUT_BACK else first_way
    lines = [""]
    if lock.provided:
        lines += [f"         You gave {lock.provided}; this change needs {lock.result.code}.", ""]
    lines += [f"         {line}".rstrip() for line in ways(first, lock.result.code, lock.command,
                                                     lock.result.change, lock.result.broken)]
    if not lock.stopped:
        lines += ["", f"         This check compared with {_short_ref(lock.result.ref)}; "
                      "the deploy decides by its own base."]
    return lines


def _pay(root: Path) -> None:
    """Shrink debt.yaml to what still stands, never growing it."""
    config, errors = config_read(root)
    if errors or config is None or not config.debt:
        return
    names, _expected, _error = list_files(root)
    infos, _own = assign(root, names, config)
    from .judge import judge_requirements
    req_errors, _hits, _asked = judge_requirements(root, infos, config)
    standing = {(f.file, f.name, error_value(f)) for f in req_errors}
    new_debt: dict[str, dict[str, str]] = {}
    for file, entries in sorted(config.debt.items()):
        for name, (value, _line) in sorted(entries.items()):
            if (file, name, value) in standing:
                new_debt.setdefault(file, {})[name] = value
    rel = (config.folder / "debt.yaml").relative_to(root).as_posix()
    if new_debt:
        import yaml
        files_file_write(root, rel, yaml.safe_dump(new_debt, sort_keys=True), replace=True)
    else:
        files_file_remove(root, rel)


def _in_git_repo(root: Path) -> bool:
    """Whether git sees root inside a work tree."""
    try:
        run = git_run(root, "rev-parse", "--is-inside-work-tree")
    except OSError:
        return False
    return run.returncode == 0 and run.stdout.strip() == b"true"


def _out(text: object) -> None:
    """One line through say, with every control character of project data escaped."""
    say(_one_line(str(text)))


def _init(root: Path, upgrade: bool = False) -> int:
    """Write the folder, or only propose when it already has patterns."""
    if not _in_git_repo(root):
        _out(f"lekalo14 init: {root} is not a git repository; "
             "init needs a git repository to list the project files")
        return 1
    if (root / ".lekalo14" / "project.yaml").is_file():
        return _init_existing(root, upgrade)
    files = _propose_files(root)
    check_errors = _probe_files(files)
    if check_errors:
        for error in check_errors:
            _out(error)
        return 1
    written = _write_files(root, files)
    config, config_errors = config_read(root)
    if config_errors or config is None:
        for error in config_errors:
            _out(error)
        return 1
    names, _expected, _error = list_files(root)
    cache = Cache()
    infos, _own = assign(root, names, config, cache)
    errors = lekalo14_report(root, profile="soft")
    debt = _debt_map(errors)
    if debt:
        try:
            _write_debt(root, debt)
        except (FileExistsError, WriteRefused):
            _out("left alone: .lekalo14/debt.yaml")
        else:
            written.append(".lekalo14/debt.yaml")
        config, config_errors = config_read(root)
        if config_errors or config is None:
            for error in config_errors:
                _out(error)
            return 1
    _init_summary(config, infos, written, debt)
    return 0


def _init_existing(root: Path, upgrade: bool) -> int:
    """The project already has a description: upgrade, check or show owners."""
    if upgrade:
        config, errors = config_read(root)
        if errors:
            for error in errors:
                _out(error)
            return 1
        _out("the newest format is in use")
        return 0
    config, errors = config_read(root)
    if errors or config is None:
        for error in errors:
            _out(error)
        return 1
    names, _expected, _error = list_files(root)
    infos, _own = assign(root, names, config)
    for info in infos:
        if info.owner is None:
            _out(f"no pattern for {info.path}")
    return 0


def _propose_files(root: Path) -> dict[str, str]:
    """Propose the files, or the starter folder until propose.py arrives."""
    try:
        from .propose import propose_files
    except ImportError:
        _out("propose.py has not arrived yet: the folder is written, "
              "the patterns come by hand for now")
        return _starter_files()
    return propose_files(root)


def _probe_files(files: dict[str, str]) -> list[Error]:
    """Check the proposed folder in a temporary project before writing it."""
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        probe = Path(tmp) / "proj"
        probe.mkdir()
        for rel, text in sorted(files.items()):
            if not rel.startswith(".lekalo14/"):
                continue
            files_file_write(probe, rel, text, replace=True)
        _config, check_errors = config_read(probe)
    return check_errors


def _write_files(root: Path, files: dict[str, str]) -> list[str]:
    """Write the proposed files that do not exist yet and name them."""
    written = []
    for rel, text in sorted(files.items()):
        try:
            files_file_write(root, rel, text)
        except (FileExistsError, WriteRefused):
            _out(f"left alone: {rel}")
            continue
        written.append(rel)
    return written


def _debt_map(errors: list[Error]) -> dict[str, dict[str, str]]:
    """Collect the old errors by file and name for debt.yaml."""
    debt: dict[str, dict[str, str]] = {}
    for error in errors:
        debt.setdefault(error.file, {})[error.name] = error_value(error)
    return debt


def _write_debt(root: Path, debt: dict[str, dict[str, str]]) -> None:
    """Write the old errors into debt.yaml."""
    import yaml
    files_file_write(root, ".lekalo14/debt.yaml", yaml.safe_dump(debt, sort_keys=True))


def _init_summary(config, infos, written: list[str], debt: dict) -> None:
    """Print what init wrote and what waits for a person."""
    patterns = sum(1 for name, pattern in config.patterns.items()
                   if not pattern.get("builtin"))
    covered = sum(1 for info in infos
                  if info.owner and not config.patterns[info.owner].get("builtin"))
    _out(f"wrote: {', '.join(written) if written else 'nothing'}")
    _out(f"patterns: {patterns}, files: {covered}")
    _out(f"debt: {sum(len(entries) for entries in debt.values())} old error(s)")
    _out(f"TODO: {len(config.todo_errors)} wait for a person")
    _out("next: answer the TODO descriptions, then run lekalo14 check")


def _starter_files() -> dict[str, str]:
    """Until propose.py arrives: the folder, no patterns yet."""
    return {".lekalo14/project.yaml": "format: 1\n"}


def _fit100(line: str) -> str:
    """One line, at most 100 characters: the description is cut, never wrapped."""
    return line if len(line) <= 100 else line[:99] + "…"


def _plural(count: int, word: str) -> str:
    """The count and the word: 1 pattern, 2 patterns."""
    return f"{count} {word}{'' if count == 1 else 's'}"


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
        for error in errors:
            _out(error)
        return 1
    names, _expected, _error = list_files(root)
    infos, _own = assign(root, names, config)
    if path in config.designs:
        for line in design_tree(path, config):
            _out(line)
        return 0
    if path:
        rel = path
        if Path(path).is_absolute():
            try:
                rel = Path(path).resolve().relative_to(root.resolve()).as_posix()
            except ValueError:
                pass
        matches = matching_patterns(rel, config)
        if not matches:
            _out(f"no pattern for {path}")
            return 1
        shown = [(name, pattern) for name, pattern, _captures in matches
                 if not (pattern.get("builtin") and _place_only(pattern))]
        shown = shown or [(name, pattern) for name, pattern, _captures in matches]
        total = sum(len(pattern.get("requirements", [])) + len(pattern.get("validators", []))
                    for _name, pattern in shown)
        _out(f"{path}  {_plural(len(shown), 'pattern')}, {_plural(total, 'demand')}")
        for name, pattern in shown:
            _out("")
            _describe_pattern(name, pattern, rel)
            for line in design_lines(name, config.designs):
                _out(_fit100(line))
        return 0
    for name, pattern in sorted(config.patterns.items()):
        count = sum(1 for info in infos if name in _map_owners(info, config))
        description = " ".join(str(pattern.get("description", "")).split())
        place = " place" if _place_only(pattern) else ""
        _out(_fit100(f"{name}: files={count}{place} description={description}"))
    for name, design in sorted(config.designs.items()):
        roles = ", ".join(one for role in design.roles for one in role.names)
        _out(_fit100(f"{name}: design pattern of {roles}"))
    _map_unused(root, config)
    _out("hint: lekalo14 map <path> says which pattern a path belongs to")
    if config.designs:
        _out(f"hint: lekalo14 map <name> shows a design pattern as a tree: {', '.join(config.designs)}")
    return 0


def _map_unused(root: Path, config) -> None:
    """Show unused validators and helpers, and which validators use each helper."""
    used = set()
    for pattern in config.patterns.values():
        used.update(ask["name"] for ask in pattern.get("validators", []))
    vfolder = root / ".lekalo14" / "validators"
    validators = sorted(path.relative_to(vfolder).with_suffix("").as_posix()
                        for path in code_files(vfolder))
    from .modules import helper_users
    for name in validators:
        if name not in used:
            _out(f"unused validator: {name}")
    hfolder = root / ".lekalo14" / "helpers"
    for path in code_files(hfolder):
        name = path.relative_to(hfolder).with_suffix("").as_posix()
        users = helper_users(root, name, validators)
        if users:
            _out(f"helper {name}: used by {', '.join(users)}")
        else:
            _out(f"unused helper: {name}")


def _shown_ask(ask: dict) -> str:
    """One validator ask for map: its name, and its settings when it has any."""
    if not ask["settings"]:
        return ask["name"]
    settings = ", ".join(f"{key}={value}" for key, value in sorted(ask["settings"].items()))
    return f"{ask['name']} ({settings})"


def _describe_pattern(name: str, pattern: dict, rel: str) -> None:
    """What one pattern asks of a file, in the shape of patterns.yaml."""
    names = next(found for found in (gap.match(rel) for gap in pattern["files"])
                 if found is not None)
    description = " ".join(str(pattern.get("description", "")).split())
    _out(_fit100(f"{name}: {description}"))
    for requirement in pattern.get("requirements", []):
        kind = "not_contain" if requirement["never"] else "contain"
        raw = requirement["gap"].raw
        try:
            shown = requirement["gap"].fill(names) or raw
        except Exception:  # noqa: BLE001
            shown = raw
        _out(_fit100(f"  {requirement['place']}: {kind}: {shown}"))
    if pattern.get("validators"):
        _out(_fit100(f"  validators: "
                      f"{', '.join(_shown_ask(ask) for ask in pattern['validators'])}"))
    if _place_only(pattern):
        _out("  demands nothing but the place")
