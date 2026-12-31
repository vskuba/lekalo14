"""The parcel and the field helpers shared by every config step."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from ..design import DESIGN_FILE
from ..gaps import GapError, gaps_line, gaps_path
from ..read import Error, YList, YMap
from ..view import Cache


@dataclass
class Field:
    """One allowed field: kind converts text, `many` lets one value stand for a list."""

    name: str
    kind: str
    required: bool = False
    many: bool = False


@dataclass
class Config:
    """The .lekalo14 folder as the checks and the ratchet read it."""

    root: Path
    folder: Path
    format: int = 1
    patterns: dict[str, dict] = field(default_factory=dict)
    ignore: list[dict] = field(default_factory=list)
    local_ignore: list[dict] | None = None  # of project_local.yaml: for the map, never for the check
    exceptions: dict[str, dict[str, tuple]] = field(default_factory=dict)
    debt: dict[str, dict[str, tuple]] = field(default_factory=dict)
    profile: str = "soft"
    timeout: int = 60
    system_only: bool = False
    pattern_list: list[dict] = field(default_factory=list)
    todo_errors: list[Error] = field(default_factory=list)
    code_hashes: dict[str, str] = field(default_factory=dict)
    designs: dict[str, object] = field(default_factory=dict)


FIELDS: dict[str, tuple[Field, ...]] = {
    "project": (
        Field("format", "int", required=True),
        Field("profile", "profile"),
        Field("timeout", "int"),
        Field("ignore", "ignore", many=True),
    ),
    "project_local": (
        Field("import", "text", required=True),
        Field("timeout", "int"),
        Field("ignore", "ignore", many=True),
    ),
    "ignore": (
        Field("files", "path", required=True, many=True),
        Field("description", "text", required=True),
    ),
    "pattern": (
        Field("description", "text", required=True),
        Field("files", "path", required=True, many=True),
        Field("except", "path", many=True),
        Field("comment", "place"),
        Field("code", "place"),
        Field("text", "place"),
        Field("anywhere", "place"),
        Field("validators", "names", many=True),
    ),
    "place": (
        Field("contain", "line", many=True),
        Field("not_contain", "line", many=True),
    ),
}
PLACE_FIELDS = ("comment", "code", "text", "anywhere")
OLD_GONE = {
    "type": "the package checks files and validators, not kinds",
    "test": "the package no longer checks links between files",
    "doc": "the package no longer checks links between files",
    "tests": "the package no longer checks links between files",
    "read_by": "the package no longer checks links between files",
    "uses": "the package no longer checks links between files",
    "advice": "a rule is required or not written",
    "empty": "check it with a validator",
    "links": "the package no longer checks links between files",
}
REMOVED_FILES = {
    "checks.py": ("no .lekalo14/checks.py",
                  "write .lekalo14/validators/<name>.py and validators: [<name>] in the pattern"),
    "links.yaml": ("no .lekalo14/links.yaml",
                   "remove it: the package no longer checks links between files"),
    "read.yaml": ("no .lekalo14/read.yaml",
                  "remove it: pages are no longer tracked"),
    "allowed.yaml": ("no .lekalo14/allowed.yaml",
                     "remove it: the permission code is the deploy's LEKALO14_CONSENT, not a project file"),
    "shared.yaml": ("no .lekalo14/shared.yaml",
                      "remove it: copy the pattern into the project"),
}
NEWEST_FORMAT = 1
LOCAL = "project_local.yaml"  # the settings of one machine, kept out of git
CONTRACT_FILES = {"project.yaml", LOCAL, "patterns.yaml", "exceptions.yaml", "debt.yaml",
                  Path(DESIGN_FILE).name, "map.html", ".gitignore"}
BAD_LITERAL = "a literal BAD text, a list of texts or a mapping of paths to texts"
BAD_EMPTY = "a non-empty BAD text, a list of texts or a mapping of paths to texts"
BAD_PATHS = "a non-empty BAD mapping of relative paths to texts"
SYSTEM_DIR = Path(__file__).resolve().parent.parent / ".lekalo14"

@dataclass
class Reading:
    """The parcel which goes through the pipe, from one filter to the next.

    `config` is None at the end when no config may be made; `done` stops the
    pipe at the same places the old `_build_config` returned early.
    """

    root: Path
    folder: Path
    raw: dict
    pattern_sources: list
    origin: str
    validate: bool
    cache: Cache
    config: Config | None
    errors: list[Error]
    done: bool = False


def _rel_raw(root: Path, path: Path) -> str:
    """The path as it is written, without following a symlink out of the project."""
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def _rel(root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(path)

def _suggest(name: str, candidates) -> str | None:
    """Did you mean: exact prefix or one letter, first by name, never a guess."""
    ordered = sorted(candidates)
    close = [one for one in ordered if _one_letter(name, one)]
    good = [one for one in ordered if one.startswith(name) or name.startswith(one)]
    return next(iter(close or good), None)


def _one_letter(a: str, b: str) -> bool:
    """One letter changed, added or left out, or two neighbours swapped."""
    if len(a) == len(b):
        differ = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
        return len(differ) == 1 or (len(differ) == 2 and differ[1] == differ[0] + 1
                                    and a[differ[0]:differ[1] + 1] == b[differ[0]:differ[1] + 1][::-1])
    short, long_ = sorted((a, b), key=len)
    return any(long_[:i] + long_[i + 1:] == short for i in range(len(long_)))


def _show(value) -> str:
    if isinstance(value, YList):
        return "[" + ", ".join(_show(item) for item in value) + "]"
    if isinstance(value, YMap):
        return "{" + ", ".join(f"{key}: {_show(item)}" for key, item in value.items()) + "}"
    return str(value)


def _place_lines(kind: str, value) -> str:
    if isinstance(value, YMap):
        parts = []
        for zone, item in value.items():
            place = "comment" if str(zone) == "docstring" else str(zone)
            if place not in PLACE_FIELDS:
                place = "text"
            parts.append(f"{place}:\n    {kind}: {_show(item)}")
        return "\n".join(parts)
    return f"text:\n    {kind}: {_show(value)}"


def _old_field(key: str, value, file: str, line: int, name: str) -> Error:
    if key == "why":
        return Error(file, line, name, "the field 'description' in place of 'why'",
                     f"write: description: {_show(value)}")
    if key in ("contain", "not_contain"):
        return Error(file, line, name,
                     f"the four place fields in place of top-level {key!r}",
                     f"write it as:\n{_place_lines(key, value)}")
    if key == "never":
        return Error(file, line, name, "the field 'not_contain' in place of 'never'",
                     f"write it as:\n{_place_lines('not_contain', value)}")
    if key == "docstring":
        return Error(file, line, name, "the place 'comment' in place of 'docstring'",
                     f"write it as:\ncomment:\n    contain: {_show(value)}")
    if key == "check":
        return Error(file, line, name, "the field 'validators' in place of 'check'",
                     f"write: validators: [{_show(value)}] and .lekalo14/validators/{_show(value)}.py")
    if key in PLACE_FIELDS:
        return Error(file, line, name, f"the place {key!r} with contain or not_contain",
                     f"write it as:\n{key}:\n    contain: {_show(value)}")
    return Error(file, line, name, f"no {key!r} field", f"remove it: {OLD_GONE[key]}")


def _check_fields(value, context: str, file: str, errors: list[Error], prefix: str = "") -> None:
    specs = FIELDS[context]
    if not isinstance(value, YMap):
        errors.append(Error(file, value.line if hasattr(value, "line") else 1, prefix or context,
                            "a mapping of fields", "write it as a mapping"))
        return
    known = {spec.name for spec in specs}
    old_seen: set[str] = set()
    for key in value:
        if key in PLACE_FIELDS and context == "pattern" and not isinstance(value[key], YMap):
            line = _key_line(value, key)
            errors.append(_old_field(key, value[key], file, line, prefix or context))
            old_seen.add(key)
            continue
        if key in known:
            continue
        line = _key_line(value, key)
        if key in OLD_GONE or key in ("why", "never", "check", "contain", "not_contain", "docstring"):
            errors.append(_old_field(key, value[key], file, line, prefix or context))
            old_seen.add(key)
            continue
        guess = _suggest(key, known)
        expected = f"a known field{', did you mean ' + repr(guess) if guess else ''}"
        errors.append(Error(file, line, prefix or context, expected,
                            f"remove {key!r} or rename it"))
    replaced = {"description"} if "why" in old_seen else set()
    for spec in specs:
        if spec.required and spec.name not in value and spec.name not in replaced:
            errors.append(Error(file, value.line, prefix or context,
                                f"the {spec.name!r} field", f"add {spec.name}: ..."))


def _as_list(value) -> list:
    if isinstance(value, YList):
        return list(value)
    return [value]


def _kind(value, kind: str, file: str, line: int, errors: list[Error]):
    if kind == "text":
        if isinstance(value, str):
            return str(value)
        errors.append(Error(file, line, "value", "a text value", "write it as text"))
        return None
    if kind == "profile":
        word = str(value) if isinstance(value, str) else ""
        if word in ("soft", "strict"):
            return word
        errors.append(Error(file, line, "profile", "soft or strict", "write profile: strict"))
        return None
    if kind == "int":
        if isinstance(value, str) and re.fullmatch(r"-?\d+", str(value)):
            return int(value)
        errors.append(Error(file, line, "value", "a whole number", "write a number"))
        return None
    if kind in ("path", "line"):
        if not isinstance(value, str):
            errors.append(Error(file, line, "value", f"a {kind}",
                                "write one path, or a list of paths" if kind == "path"
                                else "write the line in quotes"))
            return None
        try:
            return (gaps_path if kind == "path" else gaps_line)(str(value))
        except GapError as exc:
            errors.append(Error(file, line, "value", str(exc), f"fix the {kind}"))
            return None
    return value


def _key_line(value: YMap, key: str) -> int:
    """The line of one key, or of the whole mapping when the key is absent."""
    return value.key_lines.get(key, value.line)


def _line_of(value) -> int:
    return getattr(value, "line", 1)

def _paths(value: YMap, key: str, file: str, errors: list[Error]) -> list:
    """The good paths of one field, one path or a list of them."""
    found = [_kind(item, "path", file, _line_of(item), errors)
             for item in (_as_list(value[key]) if key in value else [])]
    return [path for path in found if path is not None]

def _link_on_way(folder: Path, rel: str) -> bool:
    """Whether any part of a path under folder is a symbolic link."""
    current = folder
    for part in rel.split("/"):
        current = current / part
        if current.is_symlink():
            return True
    return False
