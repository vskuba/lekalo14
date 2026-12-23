"""The three commands: init, check and map."""
from __future__ import annotations

import argparse
import sys
import tempfile
from collections import Counter
from pathlib import Path

from .config import Fault, config_read
from .files import assign, git_run, list_files
from .judge import judge_requirements
from .links import judge_links
from .report import lekalo14_report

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
    if args.command == "map":
        return _map(root, args.path)
    return _check(root, args)


def _check(root: Path, args) -> int:
    if args.pay:
        _pay(root)
    faults = lekalo14_report(root, profile=args.profile, only=args.only)
    if args.changed:
        faults = _changed_only(root, faults)
    if args.base:
        faults = faults + _base_faults(root, args.base)
    for fault in faults:
        print(fault)
    if args.profile == "soft":
        for fault in lekalo14_report(root, profile="strict", only=args.only):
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
    counts = Counter((f.file, f.name) for f in req_faults + link_faults)
    new_debt: dict[str, dict[str, int]] = {}
    for file, entries in sorted(config.debt.items()):
        for name, (count, _line) in sorted(entries.items()):
            shrunk = min(count, counts.get((file, name), 0))
            if shrunk:
                new_debt.setdefault(file, {})[name] = shrunk
    path = config.folder / "debt.yaml"
    if new_debt:
        import yaml
        path.write_text(yaml.safe_dump(new_debt, sort_keys=True), encoding="utf-8")
    elif path.exists():
        path.unlink()


def _base_faults(root: Path, ref: str) -> list[Fault]:
    """Name every weakening since ref: format, patterns, lines, ignore, exception, debt."""
    try:
        tree = git_run(root, "ls-tree", "-r", "--name-only", "-z", ref, "--", ".lekalo14")
        if tree.returncode != 0:
            return [Fault(".lekalo14/project.yaml", 1, "base", f"a commit {ref!r}",
                          "check the ref")]
    except OSError:
        return [Fault(".lekalo14/project.yaml", 1, "base", f"a commit {ref!r}", "check the ref")]
    import os
    with tempfile.TemporaryDirectory() as tmp:
        base_folder = Path(tmp) / ".lekalo14"
        base_folder.mkdir()
        for raw in tree.stdout.split(b"\0"):
            if not raw:
                continue
            rel = os.fsdecode(raw)
            shown = git_run(root, "show", f"{ref}:{rel}")
            if shown.returncode == 0:
                target = base_folder / rel[len(".lekalo14/"):]
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(shown.stdout)
        old, old_errors = config_read(Path(tmp))
        if old_errors or old is None:
            return [Fault(".lekalo14/project.yaml", 1, "base", "the old format to read",
                          "fix the old files")]
        new, new_errors = config_read(root)
        if new_errors or new is None:
            return []
    faults: list[Fault] = []
    if new.format < old.format:
        faults.append(Fault(".lekalo14/project.yaml", 1, "base",
                            f"format {old.format} or newer", "raise the format back"))
    names, _fault = list_files(root)
    for name, old_pattern in old.patterns.items():
        if old_pattern.get("builtin") or name not in new.patterns:
            if not old_pattern.get("builtin"):
                faults.append(Fault(".lekalo14/patterns.yaml", 1, "base",
                                    f"the pattern {name!r}", "restore the pattern"))
            continue
        new_pattern = new.patterns[name]
        old_lines = {(r["zone"], r["gap"].raw, r["advice"]) for r in old_pattern["requirements"]}
        new_lines = {(r["zone"], r["gap"].raw, r["advice"]) for r in new_pattern["requirements"]}
        for zone, raw, advice in old_lines - new_lines:
            if not advice and (zone, raw, True) in new_lines:
                faults.append(Fault(".lekalo14/patterns.yaml", 1, "base",
                                    f"a hard line {raw!r}", "make the line hard again"))
            else:
                faults.append(Fault(".lekalo14/patterns.yaml", 1, "base",
                                    f"the line {raw!r}", "restore the line"))
        old_matched = {p for p in names if any(g.match(p) for g in old_pattern["files"])}
        new_matched = {p for p in names if any(g.match(p) for g in new_pattern["files"])}
        if old_matched - new_matched:
            faults.append(Fault(".lekalo14/patterns.yaml", 1, "base",
                                f"the files {sorted(old_matched - new_matched)[0]!r} covered",
                                "widen files back"))
    for entry in new.ignore:
        if not any(e["files"] == entry["files"] for e in old.ignore):
            faults.append(Fault(".lekalo14/project.yaml", 1, "base",
                                "no new ignore", "drop the ignore or say why"))
    for file, entries in new.exceptions.items():
        for name in entries:
            if name not in old.exceptions.get(file, {}):
                faults.append(Fault(".lekalo14/exceptions.yaml", 1, "base",
                                    "no new exception", "drop the exception or say why"))
    for file, entries in new.debt.items():
        for name, (count, _line) in entries.items():
            if count > old.debt.get(file, {}).get(name, (0, 0))[0]:
                faults.append(Fault(".lekalo14/debt.yaml", 1, "base",
                                    "no more debt", "let the debt shrink"))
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
        files = _fallback_files()
    for rel, text in sorted(files.items()):
        target = root / rel
        if target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return 0


def _fallback_files() -> dict[str, str]:
    return {
        ".lekalo14/project.yaml": "format: 1\n",
        ".lekalo14/patterns.yaml": (
            "source:\n  why: Python files of the project.\n"
            "  files: \"**/*.py\"\n  free: yes\n"),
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
