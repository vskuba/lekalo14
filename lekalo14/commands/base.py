"""The command contract: one command is one file, one class, one instance.

A command asks the parser for its options and answers with its exit code.
The ways several commands share stand here; a way only one command uses
stays in that command's file.
"""
from __future__ import annotations

import argparse
from abc import ABC, abstractmethod
from pathlib import Path

from ..colour import _one_line, say
from ..config import Error


class Command(ABC):
    """One command of the terminal: its name, its options and its run."""

    name: str

    @abstractmethod
    def options(self, parser: argparse.ArgumentParser) -> None:
        """Add this command's arguments to its own subparser."""

    @abstractmethod
    def run(self, args: argparse.Namespace) -> int:
        """Run the command and return its exit code."""


def _out(text: object) -> None:
    """One line through say, with every control character of project data escaped."""
    say(_one_line(str(text)))


def _refused(errors: list[Error]) -> int:
    """Print the errors that stop a command; its exit code is 1."""
    for error in errors:
        _out(error)
    return 1


def _resolve(args: argparse.Namespace, attribute: str) -> Path:
    """The absolute folder of a command's root argument, as before."""
    return Path(getattr(args, attribute)).resolve()
