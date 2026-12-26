"""The check command: judge one project and say what stops it."""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from ..config import config_read
from ..files import Cache, files_file_remove, files_file_write, list_files
from ..report import Stats, check_outcome, debt_standing
from .base import Command, _resolve
from .check_report import _finish_check, _not_checked


class Check(Command):
    """`lekalo14 check`: the order of one function, then the report."""

    name = "check"

    def options(self, parser: argparse.ArgumentParser) -> None:
        """Add the check arguments, in the order the help has always shown."""
        parser.add_argument("root", nargs="?", default=".")
        parser.add_argument("--profile", choices=["soft", "strict"], default=None)
        parser.add_argument("--only", choices=["files", "structure", "patterns"])
        parser.add_argument("--changed", action="store_true")
        parser.add_argument("--time", action="store_true")
        parser.add_argument("--deploy", metavar="COMMAND",
                            help="the deploy command as it was typed, for the line a person copies: --deploy \"$0\"")
        parser.add_argument("--base", metavar="REF")
        parser.add_argument("--pay", action="store_true")

    def run(self, args: argparse.Namespace) -> int:
        """Check the root and return its exit code."""
        if args.only and args.base is not None:
            print("lekalo14 check: --only cannot be combined with --base: "
                  "--only would hide the lock", file=sys.stderr)
            return 2
        if args.deploy is not None and args.base is None:
            print("lekalo14 check: --deploy needs --base: --deploy only prints the command a "
                  "person copies when --base stops the deploy", file=sys.stderr)
            return 2
        root = _resolve(args, "root")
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
                         args.time, args.base is not None)
            return 1
        errors, soft, lock = outcome.errors, outcome.soft, outcome.lock
        if lock is not None:
            # The LOST block says these two itself. They are found as objects, not by name:
            # a pattern may demand a line that reads "permission".
            said = {id(error) for error in lock.result.errors if error.name in ("ratchet", "permission")}
            if lock.result.losses or lock.unreadable:
                errors = [error for error in errors if id(error) not in said]
            lock.command = args.deploy
        return _finish_check(errors, soft, outcome.config, lock, args, stats, start, end,
                             cache, outcome.phase1_start, outcome.phase1_end)


def _pay(root: Path) -> None:
    """Shrink debt.yaml to what still stands, never growing it."""
    config, errors = config_read(root)
    if errors or config is None or not config.debt:
        return
    listing = list_files(root)
    standing = debt_standing(root, listing[0], config, listing.gitlinks)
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


COMMAND = Check()
