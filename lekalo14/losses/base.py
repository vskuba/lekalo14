"""What every rule of the lock works with: the two sides of a change and one loss."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ..config import Config
from ..read import Error
from ..view import code_files


@dataclass
class Loss:
    """One check that became softer, with the words and the Fix a person reads."""

    file: str
    line: int
    detail: str
    fix: str
    kind: str = ""

    def error(self) -> Error:
        return Error(self.file, self.line, "ratchet", self.detail, self.fix,
                     detail=self.detail, category="patterns")


@dataclass
class Snapshot:
    """One side of the comparison: description, names, hashes, checks and demands."""

    config: Config
    names: list[str]
    hashes: dict[str, str]
    checks: set[tuple[str, str, str]]
    demands: dict[str, frozenset[str]] = field(default_factory=dict)
    rule_demands: dict[str, frozenset[str]] = field(default_factory=dict)
    owners: dict[str, tuple[str, ...]] = field(default_factory=dict)



@dataclass
class Change:
    """The base and the present description side by side, and what the rules find on the way."""

    base: Snapshot
    now: Snapshot
    code_moves: dict[str, dict[str, str]]
    cache: object = None
    targets: dict[str, str] = field(default_factory=dict)
    affected: set[str] = field(default_factory=set)
    weak: list[Error] = field(default_factory=list)

    def kept_patterns(self):
        """Every project pattern that stands on both sides: its name, how it was, how it is."""
        for name, pattern in sorted(self.base.config.patterns.items()):
            later = self.now.config.patterns.get(name)
            if not pattern.get("builtin") and later is not None:
                yield name, pattern, later

    def touch(self, file: str) -> None:
        """A loss that stands at a checked file: the demands of that file enter the code."""
        if not file.startswith(".lekalo14/") and file in self.now.demands:
            self.affected.add(file)


def pattern_file(rel: str) -> bool:
    """Whether a path is a pattern file rather than a checked project file."""
    return (rel.startswith(".lekalo14/") and rel.endswith(".yaml")
            and rel not in {".lekalo14/project.yaml", ".lekalo14/project_local.yaml", ".lekalo14/exceptions.yaml",
                            ".lekalo14/debt.yaml"})


def line_demand(req: dict) -> str:
    """One demanded or forbidden line as its kind, place and text."""
    return f"{'not_contain' if req['never'] else 'contain'} {req['place']}:{req['gap'].raw}"


def validator_demand(ask: dict) -> str:
    """One validator demand as its name and sorted arguments."""
    parts = [f"validator {ask['name']}"]
    for setting, value in sorted(ask["settings"].items()):
        parts.append(f"{setting}={value}")
    return " ".join(parts)


def code_under(folder: Path) -> dict[str, Path]:
    """Every .py file under a code folder, by its relative name without .py."""
    found: dict[str, Path] = {}
    for path in code_files(folder):
        found[path.relative_to(folder).with_suffix("").as_posix()] = path
    return found


def moved_paths(code_moves: dict[str, dict[str, str]]) -> dict[str, str]:
    """The old and the new path of every validator and helper that moved."""
    return {f".lekalo14/{kind}/{old}.py": f".lekalo14/{kind}/{new}.py"
            for kind, moves in code_moves.items() for old, new in moves.items()}


def helper_import_text(text: str, moves: dict[str, str]) -> str:
    """Validator text with helper import paths rewritten to the moved helper names."""
    for old, new in sorted(moves.items(), key=lambda pair: -len(pair[0])):
        old_dot = old.replace("/", ".")
        new_dot = new.replace("/", ".")
        text = text.replace(f"helpers.{old_dot}", f"helpers.{new_dot}")
        if "/" not in old and "/" in new:
            folder = new.rsplit("/", 1)[0].replace("/", ".")
            text = text.replace(f"from ..helpers import {old}",
                                f"from ..helpers.{folder} import {old}")
    return text

