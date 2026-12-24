"""The read-only file object a validator receives and the cache one check keeps."""
from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path, PurePosixPath

from .gaps import GAP, GapError, gaps_line, gaps_path
from .read import Error, _text_of_bytes
from .scanner import CannotTakeApart, Places, take_apart


def walk_lekalo14(folder: Path, suffix: str = "") -> list[tuple[Path, bool]]:
    """Every path under folder, sorted, with whether it is a symbolic link.
    Search: walk .lekalo14 files, symlink aware folder walk"""
    pattern = f"*{suffix}" if suffix else "*"
    return [(path, path.is_symlink()) for path in sorted(folder.rglob(pattern))] if folder.is_dir() else []


def code_files(folder: Path) -> list[Path]:
    """Every regular .py file under a code folder, sorted, without symlinks.
    Search: walk code files, python files in a folder"""
    return [path for path in sorted(folder.rglob("*.py"))
            if path.is_file() and not path.is_symlink()] if folder.is_dir() else []


def internal_parts(name: str) -> tuple[bool, str]:
    """Whether a validator name is internal, and its name without the internal prefix.
    Search: internal validator prefix, internal validator name"""
    return name.startswith("internal."), name.removeprefix("internal.")


class ViewError(ValueError):
    """A place cannot be given, with the line and the Fix a validator author reads."""

    def __init__(self, line: int, expected: str, fix: str):
        super().__init__(expected)
        self.line = line
        self.expected = expected
        self.fix = fix


@dataclass
class Cache:
    """What one check keeps: read texts, taken-apart places, modules and files."""

    texts: dict[str, tuple[str | None, Error | None]] = field(default_factory=dict)
    hashes: dict[str, str | None] = field(default_factory=dict)
    places: dict[str, Places | Exception] = field(default_factory=dict)
    modules: dict[tuple[str, str, str], object] = field(default_factory=dict)
    sources: dict[tuple[str, str, str], str] = field(default_factory=dict)
    package: str | None = None
    system_package: str | None = None
    timings: list[tuple[str, float]] = field(default_factory=list)
    root_text: str | None = None
    open_file: object | None = None
    isolation: object | None = None


def read_data(root: Path, rel: str) -> tuple[str | None, Error | None, str | None]:
    """Read one file once: its folded text, its read error and its git blob hash."""
    try:
        data = (Path(root) / rel).read_bytes()
    except OSError:
        return None, Error(rel, 1, "read", "a readable file", "make the file readable"), None
    digest = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
    text, reason = _text_of_bytes(data)
    if reason is not None:
        fix = "save the file as UTF-8" if reason == "UTF-8 text" else "save the file as text"
        return None, Error(rel, 1, "read", reason, fix), digest
    return text, None, digest


def read_text(root: Path, rel: str) -> tuple[str | None, Error | None]:
    """Read one file as UTF-8 text with line ends folded to new lines."""
    text, error, _digest = read_data(root, rel)
    return text, error


def cache_text(cache: Cache, root: Path, rel: str) -> tuple[str | None, Error | None]:
    """Read one file once in a check and remember its git blob hash."""
    key = _key(root, rel)
    if key not in cache.texts:
        text, error, digest = read_data(root, rel)
        cache.texts[key] = (text, error)
        cache.hashes[key] = digest
    return cache.texts[key]


def cache_hash(cache: Cache, root: Path, rel: str) -> str | None:
    """The git blob hash of one file, from the same read that gave its text."""
    key = _key(root, rel)
    if key not in cache.hashes:
        _text, _error, digest = read_data(root, rel)
        cache.hashes[key] = digest
    return cache.hashes[key]


def cache_places(cache: Cache, root: Path, rel: str) -> Places:
    """Take one file apart once in a check, and only when a place is asked for."""
    key = _key(root, rel)
    if key not in cache.places:
        text, error = cache_text(cache, root, rel)
        if error is not None or text is None:
            cache.places[key] = ViewError(error.line if error else 1,
                                          error.expected if error else "a readable file",
                                          error.fix if error else "make the file readable")
        else:
            try:
                cache.places[key] = take_apart(rel, text)
            except CannotTakeApart as exc:
                cache.places[key] = exc
    found = cache.places[key]
    if isinstance(found, Exception):
        raise found
    return found


class FileView:
    """One file as a validator sees it: four places, find, open and files, read-only."""

    __slots__ = ("_root", "_rel", "_cache", "_files")

    def __init__(self, root: Path, rel: str, cache: Cache, files: list[str]):
        if cache.root_text is not None:
            root_text = cache.root_text
        else:
            root_text = _root_text(str(root), os.getcwd())
        self._root = Path(root_text)
        self._rel = rel
        self._cache = cache
        self._files = files

    def __dir__(self):
        """The public names of the contract and nothing else."""
        return ["anywhere", "code", "comment", "files", "find", "line", "open", "path",
                "root", "text"]

    @property
    def path(self) -> PurePosixPath:
        """The path of this file from the project root."""
        return PurePosixPath(self._rel)

    @property
    def root(self) -> Path:
        """The project root."""
        return self._root

    def _places(self) -> Places:
        return cache_places(self._cache, self._root, self._rel)

    @property
    def comment(self) -> str:
        """Every comment, and Python docstrings, without their marks."""
        return self._places().comment

    @property
    def code(self) -> str:
        """The program without comments and without the words inside quotes."""
        places = self._places()
        if places.code is None:
            raise ViewError(1, "a file with code", "use text for this file")
        return places.code

    @property
    def text(self) -> str:
        """The words inside quotes, or everything not a comment in a file without code."""
        return self._places().text

    @property
    def anywhere(self) -> str:
        """The file as it is, line by line, without taking it apart."""
        text, error = cache_text(self._cache, self._root, self._rel)
        if error is not None or text is None:
            raise ViewError(error.line if error else 1,
                            error.expected if error else "a readable file",
                            error.fix if error else "make the file readable")
        return text

    def line(self, raw: str) -> int:
        """The number of the first raw line holding the text, or an error when none does.

        With a `*` the text is read like a pattern line: the first line that fits.
        """
        if "*" in raw:
            try:
                gap = gaps_line(raw)
            except GapError as exc:
                raise ViewError(1, str(exc), "fix the line") from None
            segment = fixed_segment(raw)
            if segment is not None and segment not in self.anywhere:
                raise ViewError(1, f"a line matching {raw!r}", f"add the line {raw!r}")
            try:
                places = self._places()
                candidates = [places.comment.splitlines()]
                if places.code is not None:
                    candidates.append(places.code.splitlines())
                candidates.append(places.text.splitlines())
            except Exception:  # noqa: BLE001
                candidates = []
            for number, raw_line in enumerate(self.anywhere.splitlines(), 1):
                for lines in candidates:
                    if number - 1 < len(lines) \
                            and gap.match(lines[number - 1].strip()) is not None:
                        return number
                if gap.match(raw_line.strip()) is not None:
                    return number
            raise ViewError(1, f"a line matching {raw!r}", f"add the line {raw!r}")
        for number, line in enumerate(self.anywhere.splitlines(), 1):
            if raw in line:
                return number
        raise ViewError(1, f"a line containing {raw!r}", f"add a line with {raw!r}")

    def find(self, raw: str) -> list:
        """The text in place of `*` on fitting place and raw lines, once per file line."""
        try:
            gaps_line(raw)
        except GapError as exc:
            raise ViewError(1, str(exc), "fix the line") from None
        pattern, stars = _find_regex(raw)
        if stars == 0:
            return []
        segment = fixed_segment(raw)
        if segment is not None and segment not in self.anywhere:
            return []
        places = self._places()
        place_lines = [places.comment.splitlines()]
        if places.code is not None:
            place_lines.append(places.code.splitlines())
        place_lines.append(places.text.splitlines())
        raw_lines = self.anywhere.splitlines()
        found = []
        for index, raw_line in enumerate(raw_lines):
            candidates = []
            for lines in place_lines:
                if index < len(lines):
                    candidates.append(lines[index])
            candidates.append(raw_line)
            for line in candidates:
                match = pattern.fullmatch(line.strip())
                if match is None:
                    continue
                values = [match.group(f"__star{star}") for star in range(stars)]
                found.append(values[0] if stars == 1 else tuple(values))
                break
        return found

    def open(self, rel: str) -> "FileView":
        """Another project file as the same kind of object."""
        if self._cache.open_file is not None:
            return self._cache.open_file(self, rel)
        raw = Path(rel)
        if raw.is_absolute() or ".." in raw.parts:
            raise ViewError(1, f"a path inside the project, not {rel!r}",
                            "write a path from the project root")
        target = (self._root / raw).resolve()
        try:
            target.relative_to(self._root)
        except ValueError:
            raise ViewError(1, f"a path inside the project, not {rel!r}",
                            "write a path from the project root") from None
        if not target.is_file():
            raise FileNotFoundError(f"{rel}: no such file in the project")
        return FileView(self._root, target.relative_to(self._root).as_posix(),
                        self._cache, self._files)

    def files(self, raw: str) -> list[str]:
        """The project files that fit, the same list check uses."""
        try:
            matcher = gaps_path(raw)
        except GapError as exc:
            raise ViewError(1, str(exc), "fix the path") from None
        return sorted(rel for rel in self._files if matcher.match(rel) is not None)


def fixed_segment(raw: str) -> str | None:
    """The longest fixed text of a line, with no spaces and no gaps, or None."""
    parts = []
    last = 0
    for match in GAP.finditer(raw):
        if match.start() > last:
            parts.append(raw[last:match.start()])
        last = match.end()
    if last < len(raw):
        parts.append(raw[last:])
    fixed = []
    for part in parts:
        run = []
        for ch in part:
            if ch.isspace():
                if run:
                    fixed.append("".join(run))
                    run = []
            else:
                run.append(ch)
        if run:
            fixed.append("".join(run))
    return max(fixed, key=len) if fixed else None


def _find_regex(raw: str) -> tuple[re.Pattern[str], int]:
    out = []
    last = 0
    names: set[str] = set()
    stars = 0
    for gap in GAP.finditer(raw):
        out.append(re.escape(raw[last:gap.start()]))
        last = gap.end()
        if gap.group(1) is not None:
            word = gap.group(1).removesuffix("?")
            if word in names:
                out.append(f"(?P={word})")
            else:
                names.add(word)
                body = "[A-Za-z0-9_.-]+?" if gap.group(1).endswith("?") else "[A-Za-z0-9_.-]+"
                out.append(f"(?P<{word}>{body})")
        elif gap.group(4):
            out.append(f"(?P<__star{stars}>.*?)")
            stars += 1
        else:
            out.append(".*")
    out.append(re.escape(raw[last:]))
    return re.compile("^" + "".join(out) + "$"), stars


@lru_cache(maxsize=128)
def _root_text(root: str, cwd: str) -> str:
    """The resolved root, remembered: resolving a path costs a syscall per part."""
    return str(Path(root).resolve())


def _key(root: Path, rel: str) -> str:
    """The cache key of one file: its resolved absolute path, without disk when already absolute."""
    parts = rel.split("/")
    if rel and not rel.startswith("/") and "\\" not in rel \
            and "." not in parts and ".." not in parts:
        root_text = str(root)
        if not Path(root_text).is_absolute():
            root_text = _root_text(root_text, os.getcwd())
        return root_text.rstrip("/") + "/" + rel
    return str((Path(root) / rel).resolve())
