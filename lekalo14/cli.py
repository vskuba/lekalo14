"""The three commands: init, check and map."""
from __future__ import annotations

import argparse
import sys
import tempfile
from collections import Counter
from pathlib import Path

from .config import Fault, config_read
from .files import Cache, assign, git_run, list_files
from .judge import _tree, judge_requirements
from .links import judge_links
from .ratchet import ratchet, summary
from .report import fault_value, lekalo14_report

TEST_FILE = '''from lekalo14 import lekalo14_check


def test_lekalo14():
    """The project obeys its patterns."""
    assert lekalo14_check(".") == []


if __name__ == "__main__":
    test_lekalo14()
'''


def main(argv=None) -> int:
    """Run one command and return its exit code."""
    parser = argparse.ArgumentParser(prog="lekalo14")
    sub = parser.add_subparsers(dest="command")
    check = sub.add_parser("check")
    check.add_argument("root", nargs="?", default=".")
    check.add_argument("--profile", choices=["soft", "strict"], default="soft")
    check.add_argument("--only", choices=["files", "structure", "links", "patterns"])
    check.add_argument("--changed", action="store_true")
    check.add_argument("--base", metavar="REF")
    check.add_argument("--pay", action="store_true")
    check.add_argument("--read", metavar="PAGE", action="append")
    check.add_argument("--allow", metavar="REASON")
    init_parser = sub.add_parser("init")
    init_parser.add_argument("root", nargs="?", default=".")
    init_parser.add_argument("--upgrade", action="store_true")
    map_parser = sub.add_parser("map")
    map_parser.add_argument("path", nargs="?")
    args = parser.parse_args(_read_args(argv))
    if args.command == "map":
        if args.path and Path(args.path).is_dir():
            return _map(Path(args.path), None)
        return _map(Path("."), args.path)
    root = Path(args.root)
    if args.command == "init":
        return _init(root, upgrade=args.upgrade)
    if args.command == "map":
        return _map(root, args.path)
    return _check(root, args)


def _check(root: Path, args) -> int:
    if getattr(args, "read", None):
        return _read(root, args.read)
    if getattr(args, "allow", None):
        return _allow(root, args.allow, args.base)
    if args.pay:
        _pay(root)
    cache = Cache()
    faults = lekalo14_report(root, profile=args.profile, only=args.only,
                             base=args.base, cache=cache)
    if args.changed:
        faults = _changed_only(root, faults)
    if args.base:
        faults = faults + [f for f in _base_faults(root, args.base) if f not in faults]
    for fault in faults:
        print(fault)
    if args.profile == "soft":
        for fault in lekalo14_report(root, profile="strict", only=args.only,
                                     cache=cache):
            if fault.soft:
                print(f"warning: {fault}", file=sys.stderr)
    return 1 if faults else 0


def _changed_only(root: Path, faults: list[Fault]) -> list[Fault]:
    names, git_fault = list_files(root)
    if git_fault is not None:
        return faults
    try:
        diff = git_run(root, "diff", "--name-only", "-z", "HEAD", "--")
        untracked = git_run(root, "ls-files", "-z", "--others", "--exclude-standard", "--")
        if diff.returncode != 0:
            return faults
    except OSError:
        return faults
    import os
    changed = {os.fsdecode(p) for p in diff.stdout.split(b"\0") if p}
    changed |= {os.fsdecode(p) for p in untracked.stdout.split(b"\0") if p}
    if any(path.startswith(".lekalo14/") for path in changed):
        return faults
    config, errors = config_read(root)
    if errors or config is None:
        return faults
    infos, _own = assign(root, names, config)
    owners = {info.path: info.owner for info in infos if info.owner}
    neighbour_patterns = set()
    for path in changed:
        if owners.get(path):
            neighbour_patterns.add(owners[path])
    for link in config.links:
        for side in ("from", "to"):
            if link[side] in neighbour_patterns:
                neighbour_patterns.add(link["from"])
                neighbour_patterns.add(link["to"])
    keep = set(changed) | {info.path for info in infos if info.owner in neighbour_patterns}
    return [f for f in faults if f.file in keep or f.category == "patterns"]


def _pay(root: Path) -> None:
    """Shrink debt.yaml to what still stands, never growing it."""
    config, errors = config_read(root)
    if errors or config is None or not config.debt:
        return
    names, _fault = list_files(root)
    infos, _own = assign(root, names, config)
    req_faults, _hits = judge_requirements(root, infos, config)
    link_faults, _hit, _t = judge_links(root, infos, config, names)
    standing = {(f.file, f.name, fault_value(f)) for f in req_faults + link_faults}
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


def _base_faults(root: Path, ref: str) -> list[Fault]:
    """The checks lost since ref, plus the summary line."""
    print(summary(root, ref))
    faults = ratchet(root, ref) or []
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        base_root = Path(tmp) / "base"
        base_root.mkdir()
        from .ratchet import _unpack
        if _unpack(root, ref, base_root):
            old, old_errors = config_read(base_root)
            new, new_errors = config_read(root)
            if not old_errors and not new_errors and old is not None and new is not None:
                for entry in new.ignore:
                    if not any(e["files"] == entry["files"] for e in old.ignore):
                        faults.append(Fault(".lekalo14/project.yaml", 1, "base",
                                            "no new ignore", "drop the ignore or say why"))
    return faults

def _init(root: Path, upgrade: bool = False) -> int:
    """Write the folder and the test, or only propose when it already has patterns."""
    if (root / ".lekalo14" / "project.yaml").is_file():
        if upgrade:
            print("the newest format is in use")
            return 0
        config, errors = config_read(root)
        if errors or config is None:
            for fault in errors:
                print(fault)
            return 1
        names, _fault = list_files(root)
        infos, _own = assign(root, names, config)
        for info in infos:
            if info.owner is None:
                print(f"no pattern for {info.path}")
        return 0
    try:
        from .propose import propose_files
        files = propose_files(root)
    except ImportError:
        print("propose.py has not arrived yet: the folder and the test are written, "
              "the patterns come by hand for now")
        files = _starter_files()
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
    if check_errors:
        for fault in check_errors:
            print(fault)
        return 1
    written = []
    for rel, text in sorted(files.items()):
        target = root / rel
        if target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        written.append(rel)
    from .links import _occurrences, fingerprint
    config, errors = config_read(root)
    if errors or config is None:
        for fault in errors:
            print(fault)
        return 1
    names, _fault = list_files(root)
    cache = Cache()
    infos, _own = assign(root, names, config, cache)
    present = set(names)
    reads = {}
    for info in infos:
        if info.owner is None or info.text is None:
            continue
        pattern = config.patterns.get(info.owner, {})
        field = pattern.get("type_fields", {}).get("doc")
        if not field or field.get("path") is None:
            continue
        for line, captures in _occurrences(root, info, pattern, cache):
            target = field["path"].fill(captures)
            if target is None or target not in present:
                continue
            tree, _fault = _tree(info, cache)
            reads[target] = fingerprint(info.text, info.path, cache, tree)
    if reads:
        import yaml
        (root / ".lekalo14" / "read.yaml").write_text(
            yaml.safe_dump(reads, sort_keys=True), encoding="utf-8")
        written.append(".lekalo14/read.yaml")
        config, errors = config_read(root)
        if errors or config is None:
            for fault in errors:
                print(fault)
            return 1
    faults = lekalo14_report(root, profile="soft")
    debt: dict[str, dict[str, str]] = {}
    for fault in faults:
        debt.setdefault(fault.file, {})[fault.name] = fault_value(fault)
    if debt:
        import yaml
        (root / ".lekalo14" / "debt.yaml").write_text(
            yaml.safe_dump(debt, sort_keys=True), encoding="utf-8")
        written.append(".lekalo14/debt.yaml")
        config, errors = config_read(root)
        if errors or config is None:
            for fault in errors:
                print(fault)
            return 1
    patterns = sum(1 for name, pattern in config.patterns.items()
                   if not pattern.get("builtin"))
    covered = sum(1 for info in infos
                  if info.owner and not config.patterns[info.owner].get("builtin"))
    print(f"wrote: {', '.join(written) if written else 'nothing'}")
    print(f"patterns: {patterns}, files: {covered}")
    print(f"debt: {sum(len(entries) for entries in debt.values())} old fault(s)")
    print(f"TODO: {len(config.todo_faults)} wait for a person")
    print("next: answer the TODO reasons, then run python -m lekalo14 check --profile strict .")
    return 0


def _starter_files() -> dict[str, str]:
    """Until propose.py arrives: the folder and the test, no patterns yet."""
    return {
        ".lekalo14/project.yaml": "format: 1\n",
        "tests/test_lekalo14.py": TEST_FILE,
    }


def _map(root: Path, path: str | None) -> int:
    config, errors = config_read(root)
    if errors or config is None:
        for fault in errors:
            print(fault)
        return 1
    names, _fault = list_files(root)
    infos, _own = assign(root, names, config)
    if path:
        info = next((i for i in infos if i.path == path), None)
        if info is None:
            print(f"no such file: {path}")
            return 1
        print(f"{path} -> {info.owner or 'no pattern'}")
        neighbours = {link["from"] for link in config.links if link["to"] == info.owner}
        neighbours |= {link["to"] for link in config.links if link["from"] == info.owner}
        for other in sorted(neighbours):
            print(f"  neighbour {other}:")
            for info2 in infos:
                if info2.owner == other:
                    print(f"    {info2.path}")
        return 0
    for name, pattern in sorted(config.patterns.items()):
        count = sum(1 for info in infos if info.owner == name)
        print(f"{name}: {count} file(s)")
    for link in config.links:
        print(f"link: {link['from']} {'<->' if link['back'] else '->'} {link['to']}")
    return 0


def _read_args(argv):
    """Turn `--read a b` plus a trailing root folder into repeated --read values."""
    raw = list(sys.argv[1:] if argv is None else argv)
    out: list[str] = []
    index = 0
    while index < len(raw):
        if raw[index] != "--read":
            out.append(raw[index])
            index += 1
            continue
        values, end = [], index + 1
        while end < len(raw) and not raw[end].startswith("-"):
            values.append(raw[end])
            end += 1
        trailing = []
        if len(values) > 1 and Path(values[-1]).is_dir():
            values, trailing = values[:-1], [values[-1]]
        for value in values:
            out.extend(["--read", value])
        out.extend(trailing)
        index = end
    return out


def _read(root: Path, pages: str | list[str]) -> int:
    """Record that the pages were read against the current files they document."""
    if isinstance(pages, str):
        pages = [pages]
    config, errors = config_read(root)
    if errors or config is None:
        for fault in errors:
            print(fault)
        return 1
    names, _fault = list_files(root)
    cache = Cache()
    infos, _own = assign(root, names, config, cache)
    from .links import _occurrences, fingerprint
    fingerprints = dict(config.read_fingerprints)
    failed, changed = False, False
    for page in pages:
        found = False
        for info in infos:
            if info.owner is None or info.text is None:
                continue
            pattern = config.patterns.get(info.owner, {})
            field = pattern.get("type_fields", {}).get("doc")
            if not field or field.get("path") is None:
                continue
            for line, names in _occurrences(root, info, pattern, cache):
                if field["path"].fill(names) == page:
                    tree, _tree_fault = _tree(info, cache)
                    fingerprints[page] = fingerprint(info.text, info.path, cache, tree)
                    print(f"read: {page} against {info.path}")
                    found = changed = True
                    break
            if found:
                break
        if not found:
            print(f"no page {page!r} in the description")
            failed = True
    if changed:
        import yaml
        config.folder.joinpath("read.yaml").write_text(
            yaml.safe_dump(fingerprints, sort_keys=True), encoding="utf-8")
    return 1 if failed else 0



def _allow(root: Path, reason: str, base: str | None) -> int:
    """Print the lost checks and, on a terminal only, permit them with a reason."""
    lost = ratchet(root, base)
    if lost is None:
        print("no base to compare against")
        return 1
    for fault in lost:
        print(fault)
    if not sys.stdin.isatty():
        print("no terminal: a person has to run this at a terminal; nothing was written")
        return 0
    print(f'Permit? type yes')
    if input().strip() != "yes":
        print("not permitted")
        return 1
    config, errors = config_read(root)
    if errors or config is None:
        for fault in errors:
            print(fault)
        return 1
    import yaml
    allowed: dict[str, dict[str, str]] = {
        file: dict(entries) for file, entries in config.allowed.items()}
    for fault in lost:
        allowed.setdefault(fault.file, {})[fault.detail] = reason
    config.folder.joinpath("allowed.yaml").write_text(
        yaml.safe_dump(allowed, sort_keys=True), encoding="utf-8")
    print(f"allowed: {len(lost)} check(s)")
    return 0
