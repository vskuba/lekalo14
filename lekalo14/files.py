"""List and write the files of a project: git listing, patterns, one safe writer."""
from __future__ import annotations

import errno
import os
import re
import subprocess
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from .config import Config, Error
from .view import Cache, cache_text, read_text


@dataclass
class FileInfo:
    """One project file: who owns it, what its path remembered, what it says."""

    path: str
    owner: str | None = None
    captures: dict[str, str] = field(default_factory=dict)
    matches: list[tuple[str, dict]] = field(default_factory=list)
    text: str | None = None
    read_error: Error | None = None
    symlink_out: bool = False


def git_env() -> dict[str, str]:
    """The environment for git: no GIT_* leaks, no fsmonitor, no replacements."""
    return {**{key: value for key, value in os.environ.items()
               if not key.startswith("GIT_")},
            "GIT_NO_REPLACE_OBJECTS": "1"}


def git_run(root: Path, *args: str,
            input: bytes | None = None) -> subprocess.CompletedProcess:
    """Run git read-only, with the fsmonitor switched off."""
    return subprocess.run(
        ["git", "--no-replace-objects", "-C", str(root),
         "-c", "core.fsmonitor=false", "-c", "core.untrackedCache=false", *args],
        input=input, capture_output=True, env=git_env(), check=False)


def list_files(root: Path) -> tuple[list[str], list[str], Error | None]:
    """The judged files, every path git names that stands on disk, and the git error."""
    names, expected, error, gitlinks = _file_listing(root)
    return _FileList(names, expected, error, gitlinks)


class WriteRefused(OSError):
    """A write that would pass through a link or leave the project."""


def files_file_write(root, rel, data, replace: bool = False) -> None:
    """Write one file under root, refusing a link in any path part; False keeps existing.

    Search: safe write file, write without links, write inside project.
    """
    parent_fd, name = _open_parent(root, rel, create=True)
    try:
        flags = os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC
        flags |= os.O_TRUNC if replace else os.O_EXCL
        try:
            file_fd = os.open(name, flags, 0o666, dir_fd=parent_fd)
        except OSError as exc:
            if exc.errno in (errno.ELOOP, errno.ENOTDIR):
                raise WriteRefused(f"a link in the path of {rel}") from exc
            raise
        with os.fdopen(file_fd, "wb") as stream:
            stream.write(data.encode("utf-8") if isinstance(data, str) else data)
    finally:
        os.close(parent_fd)


def files_file_remove(root, rel) -> bool:
    """Remove one file under root without following its last name; False when absent.

    Search: safe remove file, remove without links, remove inside project.
    """
    try:
        parent_fd, name = _open_parent(root, rel, create=False)
    except FileNotFoundError:
        return False
    try:
        try:
            os.unlink(name, dir_fd=parent_fd)
        except FileNotFoundError:
            return False
        return True
    finally:
        os.close(parent_fd)


def _file_listing(root: Path) -> tuple[list[str], list[str], Error | None, list[str]]:
    """The files, expected paths, git error and submodule paths git names."""
    if not root.is_dir():
        return [], [], Error(str(root), 1, "root", "an existing project folder",
                             "check the path"), []
    try:
        run = git_run(root, "ls-files", "-z", "--cached", "--others",
                      "--exclude-standard", "--stage")
    except OSError:
        return [], [], Error(".", 1, "git", "a git repository",
                             "run git init or check the path"), []
    if run.returncode != 0:
        return [], [], Error(".", 1, "git", "a git repository",
                             "check that this is a git repository"), []
    entries = _git_entries(run.stdout)
    expected = sorted({name for name, mode in entries if _stands(root, name, mode)})
    gitlinks = sorted({name for name, mode in entries if mode == "160000"})
    return list(expected), expected, None, gitlinks


class _FileList(tuple):
    """The three parts of a file listing, with submodule paths kept beside them."""

    def __new__(cls, names, expected, error, gitlinks):
        obj = super().__new__(cls, (names, expected, error))
        obj.gitlinks = gitlinks
        return obj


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


def _pattern_list(config: Config) -> list[dict]:
    """Every pattern in the one order: system first, then project."""
    if config.pattern_list:
        return config.pattern_list
    return list(config.patterns.values())


def matching_patterns(rel: str, config: Config,
                      include_project: bool = True) -> list[tuple[str, dict, dict]]:
    """Every pattern that matches one path, system first, with its captures."""
    found: list[tuple[str, dict, dict]] = []
    for pattern in _pattern_list(config):
        if not pattern.get("builtin") and not include_project:
            continue
        if any(gap.match(rel) is not None for gap in pattern.get("except", [])):
            continue
        for gap in pattern.get("files", []):
            captures = gap.match(rel)
            if captures is not None:
                found.append((pattern["name"], pattern, captures))
                break
    return found


def _owner(rel: str, config: Config,
           matches: list[tuple[str, dict, dict]] | None = None) -> tuple[str | None, dict, list[str]]:
    """Who owns one path for map and lock: system fixed names win, then project, then system."""
    if matches is None:
        matches = matching_patterns(rel, config)
    project_hits = [(name, captures) for name, pattern, captures in matches
                    if not pattern.get("builtin")]
    system_hits = [(name, captures) for name, pattern, captures in matches
                   if pattern.get("builtin")]
    fixed = sorted(hit for hit in system_hits if hit[0] in ("lekalo", "lekalo_test"))
    if fixed:
        return fixed[0][0], fixed[0][1], []
    if len(project_hits) == 1:
        return project_hits[0][0], project_hits[0][1], []
    if len(project_hits) > 1:
        names_hit = sorted(name for name, _captures in project_hits)
        return names_hit[0], project_hits[0][1], names_hit
    if len(system_hits) > 1:
        ordered = sorted(system_hits)
        return ordered[0][0], ordered[0][1], []
    if len(system_hits) == 1:
        return system_hits[0][0], system_hits[0][1], []
    return None, {}, []


def assign(root: Path, names: list[str], config: Config,
           cache: Cache | None = None,
           gitlinks: Iterable[str] = ()) -> tuple[list[FileInfo], list[Error]]:
    """Give every file its matching patterns, system first, then project patterns."""
    infos: list[FileInfo] = []
    errors: list[Error] = []
    gitlink_set = set(gitlinks)
    for rel in names:
        ignored = _is_ignored(rel, config)
        matches = matching_patterns(rel, config, include_project=not ignored)
        if ignored and not matches:
            continue
        absolute = root / rel
        is_link = absolute.is_symlink()
        link = _link_kind(root, absolute) if is_link else ""
        symlink_out = link == "outside"
        info = FileInfo(path=rel, symlink_out=symlink_out)
        info.matches = [(name, captures) for name, _pattern, captures in matches]
        gitlink = rel in gitlink_set
        owner, captures, competing = _owner(rel, config, matches)
        if ignored:
            owner, captures, competing = (None, {}, [])
            system_matches = [(name, captures) for name, pattern, captures in matches
                              if pattern.get("builtin")]
            if system_matches:
                owner, captures = system_matches[0]
        info.owner, info.captures = owner, captures
        if link == "outside":
            errors.append(Error(rel, 1, "files",
                                "the link leads outside the project: replace it with a regular file or remove it",
                                "", raw=True))
        elif link == "nowhere":
            errors.append(Error(rel, 1, "files",
                                "the link leads nowhere: remove it or correct its target",
                                "", raw=True))
        elif link == "folder" and _asks_content(info.matches, config):
            errors.append(Error(rel, 1, "files",
                                "a link to a folder has no content to check: put the file here, or give the link its own pattern without demands",
                                "", raw=True))
        elif link == "special" and _asks_content(info.matches, config):
            errors.append(Error(rel, 1, "files",
                                "a link to a named pipe or device has no content to check: replace it with a regular file or remove it",
                                "", raw=True))
        elif not is_link and (absolute.is_dir() or gitlink) \
                and _asks_content(info.matches, config):
            errors.append(Error(rel, 1, "files",
                                "a submodule is not checked: check it in its own repository, and give it its own pattern without demands",
                                "", raw=True))
        elif not is_link and not absolute.exists() and not gitlink \
                and _asks_content(info.matches, config):
            errors.append(Error(rel, 1, "read", "a file that stays while the check runs",
                                "run the check again"))
        elif not is_link and not absolute.is_file() and _asks_content(info.matches, config):
            if absolute.is_fifo():
                errors.append(Error(rel, 1, "files",
                                    "a named pipe has no content to check: replace it with a regular file or remove it",
                                    "", raw=True))
            else:
                errors.append(Error(rel, 1, "files",
                                    "a socket or device has no content to check: replace it with a regular file or remove it",
                                    "", raw=True))
        if not matches:
            nearest, part = _nearest(rel, config)
            errors.append(Error(rel, 1, "files", f"a pattern; nearest is {nearest!r} ({part})",
                                "add a pattern, or widen the nearest one"))
        if not gitlink and _has_content(absolute, link) \
                and _asks_content(info.matches, config):
            if cache is not None:
                text, error = cache_text(cache, root, rel)
            else:
                text, error = read_text(root, rel)
            info.text, info.read_error = text, error
            if error is not None:
                errors.append(Error(rel, 1, "files",
                                    "not a text file, so its content cannot be checked: "
                                    "give it its own pattern without demands",
                                    "", raw=True))
        infos.append(info)
    return infos, errors


def _contentless_paths(root: Path, names: Iterable[str],
                       cache: Cache | None = None) -> set[str]:
    """The paths whose content is not read: links without a file, submodules and unreadable files."""
    root = Path(root)
    out: set[str] = set()
    for rel in names:
        path = root / rel
        if path.is_symlink():
            if _link_kind(root, path) != "file":
                out.add(rel)
                continue
        elif not path.is_file():
            out.add(rel)
            continue
        if cache is not None:
            text, error = cache_text(cache, root, rel)
        else:
            text, error = read_text(root, rel)
        if error is not None or text is None:
            out.add(rel)
    return out


def _segment_fits(segment: str, part: str) -> bool:
    """Does one path segment fit one folder name, gaps and stars included?"""
    regex = ""
    index = 0
    while index < len(segment):
        if segment[index] == "{":
            end = segment.find("}", index)
            regex += "[A-Za-z0-9_-]*" if segment[index + 1:end].endswith("?") else "[A-Za-z0-9_-]+"
            index = end + 1
        elif segment[index] == "*":
            regex += "[^/]*"
            index += 1
        else:
            regex += re.escape(segment[index])
            index += 1
    return re.fullmatch(regex, part) is not None


def _git_entries(data: bytes) -> list[tuple[str, str | None]]:
    """The names git lists and their index mode; an untracked name has no mode."""
    entries: list[tuple[str, str | None]] = []
    for part in data.split(b"\0"):
        if not part:
            continue
        text = os.fsdecode(part)
        head, tab, name = text.partition("\t")
        if tab and re.fullmatch(r"[0-7]{6} [0-9a-f]{40,64} [0-3]", head):
            entries.append((name, head.split()[0]))
        else:
            entries.append((text, None))
    return entries


def _stands(root: Path, name: str, mode: str | None) -> bool:
    """Is the path on disk the kind git names: a file, a link or a gitlink folder?"""
    path = root / name
    if mode == "160000":
        return True
    if path.is_file() or path.is_symlink():
        return True
    return path.exists() and not path.is_dir()


def _link_kind(root: Path, absolute: Path) -> str:
    """One link's kind: outside, nowhere, folder or file, by its resolved target."""
    try:
        target = absolute.resolve(strict=False)
    except (OSError, RuntimeError):
        return "nowhere"
    try:
        target.relative_to(root.resolve())
    except ValueError:
        return "outside"
    if not target.exists():
        return "nowhere"
    if target.is_dir():
        return "folder"
    return "file" if target.is_file() else "special"


def _has_content(absolute: Path, link: str) -> bool:
    """Is the path a regular file (possibly reached through a link) with text to read?"""
    if link:
        return link == "file"
    return absolute.is_file()


def _asks_content(matches: list[tuple[str, dict]], config: Config) -> bool:
    """Does any pattern that judged this path ask for its content?"""
    for name, _captures in matches:
        pattern = config.patterns.get(name, {})
        if pattern.get("requirements") or pattern.get("validators"):
            return True
    return False


def _is_ignored(rel: str, config: Config) -> bool:
    return any(gap.match(rel) is not None for entry in config.ignore for gap in entry["files"])


def _open_parent(root, rel, create: bool):
    """Open the real parent directory of rel and return its fd with the last name."""
    root = Path(root).resolve()
    parts = Path(rel).parts
    if Path(rel).is_absolute() or not parts or any(part in ("", ".", "..") for part in parts):
        raise WriteRefused(f"a path inside the project, not {rel!r}")
    flags = os.O_RDONLY | os.O_DIRECTORY
    fd = os.open(root, flags)
    try:
        for part in parts[:-1]:
            try:
                next_fd = os.open(part, flags | os.O_NOFOLLOW, dir_fd=fd)
            except FileNotFoundError:
                if not create:
                    raise
                os.mkdir(part, 0o777, dir_fd=fd)
                next_fd = os.open(part, flags | os.O_NOFOLLOW, dir_fd=fd)
            except OSError as exc:
                if exc.errno in (errno.ELOOP, errno.ENOTDIR):
                    raise WriteRefused(f"a link in the path of {rel}") from exc
                raise
            os.close(fd)
            fd = next_fd
        return fd, parts[-1]
    except BaseException:
        os.close(fd)
        raise
