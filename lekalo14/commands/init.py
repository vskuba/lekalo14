"""The init command: propose a description for a project that has none yet."""
from __future__ import annotations

import argparse
from pathlib import Path

from ..config import Error, config_read
from ..files import (Cache, WriteRefused, assign, files_file_write, git_run, list_files)
from ..ignored import ignored_local_write
from ..report import error_value, lekalo14_report
from .base import Command, _out, _refused, _resolve


class Init(Command):
    """`lekalo14 init`: write the folder, or only propose when it already has patterns."""

    name = "init"

    def options(self, parser: argparse.ArgumentParser) -> None:
        """Add the init arguments: a root and the upgrade flag."""
        parser.add_argument("root", nargs="?", default=".")
        parser.add_argument("--upgrade", action="store_true")

    def run(self, args: argparse.Namespace) -> int:
        """Init the root and return its exit code."""
        return _init(_resolve(args, "root"), upgrade=args.upgrade)


def _init(root: Path, upgrade: bool = False) -> int:
    """Write the folder, or only propose when it already has patterns."""
    if not _in_git_repo(root):
        _out(f"lekalo14 init: {root} is not a git repository; "
             "init needs a git repository to list the project files")
        return 1
    if (root / ".lekalo14" / "project.yaml").is_file():
        if ignored_local_write(root):  # a fresh clone: git does not bring this file
            _out("wrote: .lekalo14/project_local.yaml")
        return _init_existing(root, upgrade)
    from ..propose import propose_files
    files = propose_files(root)
    check_errors = _probe_files(files)
    if check_errors:
        return _refused(check_errors)
    written = _write_files(root, files)
    if ignored_local_write(root):
        written.append(".lekalo14/project_local.yaml")
    config, config_errors = config_read(root)
    if config_errors or config is None:
        return _refused(config_errors)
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
            return _refused(config_errors)
    _init_summary(config, infos, written, debt)
    return 0


def _init_existing(root: Path, upgrade: bool) -> int:
    """The project already has a description: upgrade, check or show owners."""
    config, errors = config_read(root)
    if errors or config is None:
        return _refused(errors)
    if upgrade:
        _out("the newest format is in use")
        return 0
    names, _expected, _error = list_files(root)
    infos, _own = assign(root, names, config)
    for info in infos:
        if info.owner is None:
            _out(f"no pattern for {info.path}")
    return 0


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


def _in_git_repo(root: Path) -> bool:
    """Whether git sees root inside a work tree."""
    try:
        run = git_run(root, "rev-parse", "--is-inside-work-tree")
    except OSError:
        return False
    return run.returncode == 0 and run.stdout.strip() == b"true"


COMMAND = Init()
