"""List the files of a project with git and give each one its pattern."""
from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from .config import Config, Fault


@dataclass
class FileInfo:
    """One project file: who owns it, what its path remembered, what it says."""

    path: str
    owner: str | None = None
    captures: dict[str, str] = field(default_factory=dict)
    text: str | None = None
    read_fault: Fault | None = None
    symlink_out: bool = False


@dataclass
class Cache:
    """What one run keeps for a file: its text, parsed tree, zone texts and fingerprint."""

    texts: dict[str, str | None] = field(default_factory=dict)
    read_faults: dict[str, Fault | None] = field(default_factory=dict)
    trees: dict[str, tuple[object | None, Fault | None]] = field(default_factory=dict)
    zones: dict[tuple[str, str], tuple[str | None, Fault | None]] = field(default_factory=dict)
    docstrings: dict[str, tuple[int, str]] = field(default_factory=dict)
    fingerprints: dict[str, str] = field(default_factory=dict)


def git_env() -> dict[str, str]:
    """The environment for git: no GIT_* leaks, no fsmonitor."""
    return {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}


def git_run(root: Path, *args: str) -> subprocess.CompletedProcess:
    """Run git read-only, with the fsmonitor switched off."""
    return subprocess.run(
        ["git", "-C", str(root), "-c", "core.fsmonitor=false", "-c", "core.untrackedCache=false",
         *args],
        capture_output=True, env=git_env(), check=False)


def list_files(root: Path) -> tuple[list[str], Fault | None]:
    """Every file of the project, NUL-separated so new lines in names survive."""
    if not root.is_dir():
        return [], Fault(str(root), 1, "root", "an existing project folder",
                         "check the path")
    try:
        run = git_run(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    except OSError:
        return [], Fault(".", 1, "git", "a git repository", "run git init or check the path")
    if run.returncode != 0:
        return [], Fault(".", 1, "git", "a git repository",
                         "check that this is a git repository")
    names = [os.fsdecode(part) for part in run.stdout.split(b"\0") if part]
    return sorted({name for name in names if (root / name).is_file()}), None


def read_text(root: Path, path: str) -> tuple[str | None, Fault | None]:
    """Read one file as text with line ends folded to new lines."""
    try:
        data = (root / path).read_bytes()
    except OSError:
        return None, Fault(path, 1, "read", "a readable file", "make the file readable")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None, Fault(path, 1, "read", "UTF-8 text", "save the file as UTF-8")
    return text.replace("\r\n", "\n").replace("\r", "\n"), None


def _nearest(rel: str, config: Config) -> tuple[str, str]:
    """Nearest pattern by equal path segments, then name; and the part that does not fit."""
    best: tuple[int, str, str] = (-1, "", "")
    parts = rel.split("/")
    for name, pattern in sorted(config.patterns.items()):
        for gap in pattern.get("files", []):
            score = 0
            first_bad = ""
            for index, segment in enumerate(gap.raw.split("/")):
                if index >= len(parts):
                    first_bad = f"{segment!r} is missing"
                    break
                if segment == "**":
                    continue
                if _segment_fits(segment, parts[index]):
                    score += 1
                elif not first_bad:
                    first_bad = f"{parts[index]!r} does not fit {segment!r}"
            if score > best[0] or (score == best[0] and (best[1] == "" or name < best[1])):
                best = (score, name, first_bad or "the shape does not fit")
    return best[1] or "?", best[2] or "the shape does not fit"


def _owner(rel: str, config: Config) -> tuple[str | None, dict, list[str]]:
    """Who owns one path, and the competing names when there are two."""
    project_hits: list[tuple[str, dict]] = []
    builtin_hits: list[tuple[str, dict]] = []
    for name, pattern in config.patterns.items():
        if any(gap.match(rel) is not None for gap in pattern.get("except", [])):
            continue
        for gap in pattern.get("files", []):
            captures = gap.match(rel)
            if captures is not None:
                (builtin_hits if pattern.get("builtin") else project_hits).append((name, captures))
                break
    fixed = sorted(hit for hit in builtin_hits
                   if hit[0] in ("lekalo", "lekalo_test"))
    if fixed:
        return fixed[0][0], fixed[0][1], []
    if len(project_hits) == 1:
        return project_hits[0][0], project_hits[0][1], []
    if len(project_hits) > 1:
        names_hit = sorted(name for name, _c in project_hits)
        return names_hit[0], project_hits[0][1], names_hit
    if len(builtin_hits) > 1:
        return sorted(builtin_hits)[0][0], sorted(builtin_hits)[0][1], []
    if len(builtin_hits) == 1:
        return builtin_hits[0][0], builtin_hits[0][1], []
    return None, {}, []


def assign(root: Path, names: list[str], config: Config,
           cache: Cache | None = None) -> tuple[list[FileInfo], list[Fault]]:
    """Give every file exactly one pattern; project patterns win over built-in ones."""
    infos: list[FileInfo] = []
    faults: list[Fault] = []
    for rel in names:
        if _is_ignored(rel, config):
            continue
        absolute = root / rel
        symlink_out = absolute.is_symlink() and not _inside(root, absolute)
        info = FileInfo(path=rel, symlink_out=symlink_out)
        owner, captures, competing = _owner(rel, config)
        info.owner, info.captures = owner, captures
        if len(competing) > 1:
            faults.append(Fault(rel, 1, "files", f"one pattern, not {', '.join(competing)}",
                                "add except to one pattern so it wins"))
        elif owner is None:
            nearest, part = _nearest(rel, config)
            faults.append(Fault(rel, 1, "files", f"one pattern; nearest is {nearest!r} ({part})",
                                "add a pattern, or widen the nearest one"))
        if not symlink_out:
            if cache is not None and rel in cache.texts:
                text, fault = cache.texts[rel], cache.read_faults.get(rel)
            else:
                text, fault = read_text(root, rel)
                if cache is not None:
                    cache.texts[rel] = text
                    cache.read_faults[rel] = fault
            info.text, info.read_fault = text, fault
            if fault is not None:
                faults.append(fault)
        infos.append(info)
    return infos, faults


def _segment_fits(segment: str, part: str) -> bool:
    """Does one path segment fit one folder name, gaps and stars included?"""
    regex = ""
    index = 0
    while index < len(segment):
        if segment[index] == "{":
            end = segment.find("}", index)
            regex += "[a-z0-9_]*" if segment[index + 1:end].endswith("?") else "[a-z0-9_]+"
            index = end + 1
        elif segment[index] == "*":
            regex += "[^/]*"
            index += 1
        else:
            regex += re.escape(segment[index])
            index += 1
    return re.fullmatch(regex, part) is not None


def _inside(root: Path, path: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except (ValueError, OSError):
        return False


def _is_ignored(rel: str, config: Config) -> bool:
    return any(gap.match(rel) is not None for entry in config.ignore for gap in entry["files"])
