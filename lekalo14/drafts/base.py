"""The draft a step passes on: what the steps share, and what they make."""
from __future__ import annotations

import fnmatch
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Draft:
    """One draft of patterns on its way through the steps, with the paths it drafts."""

    root: Path
    paths: list[str]
    all_paths: list[str]
    patterns: list[dict] = field(default_factory=list)

    @property
    def taken(self) -> set[str]:
        """The files of the patterns made so far: every step asks only what is left."""
        taken: set[str] = set()
        for pattern in self.patterns:
            taken.update(pattern["files"])
        return taken


def _clean_name(word):
    """A pattern name with only lower-case ASCII letters, digits and underscores."""
    word = word.strip('_.-').lower()
    return ''.join(ch if ch.isascii() and (ch.isalnum() or ch == '_') else '_' for ch in word).strip('_')


def _key(path):
    """The shape of a path: first folder, depth, extension and test name flag."""
    parts = path.split('/')
    stem = Path(path).stem
    test = Path(path).suffix == '.py' and (stem.endswith('_test') or stem.startswith('test_'))
    return (parts[0] if len(parts) > 1 else '.', len(parts), Path(path).suffix, test)


def _builtin(path):
    """Whether a path is a file of a built-in pattern, at the place its pattern names."""
    name = path.rsplit("/", 1)[-1]
    if path.startswith(".lekalo14/") or name in {"__init__.py", "test_lekalo14.py", "conftest.py"}:
        return True
    if "/" in path:
        return False
    return name in {"README.md", "LICENSE", ".gitignore", "pyproject.toml", "pytest.ini"} \
        or fnmatch.fnmatch(name, "requirements*.txt")
