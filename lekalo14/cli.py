"""The three commands: init, check and map, one file each in commands/."""
from __future__ import annotations

import argparse
import sys

from .commands import COMMANDS


def main(argv=None) -> int:
    """Run one command and return its exit code."""
    parser = _parser()
    args = parser.parse_args(argv)
    if sys.platform == "win32":
        print("lekalo14: Windows is not supported; use Linux or macOS", file=sys.stderr)
        return 2
    command = next((one for one in COMMANDS if one.name == args.command), None)
    if command is None:
        parser.print_help(sys.stderr)
        return 2
    return command.run(args)


def _parser() -> argparse.ArgumentParser:
    """The command line of the package: one place, so tests can read every option."""
    parser = argparse.ArgumentParser(prog="lekalo14")
    sub = parser.add_subparsers(dest="command")
    for command in COMMANDS:
        command.options(sub.add_parser(command.name))
    return parser
