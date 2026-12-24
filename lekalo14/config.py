"""Read the .lekalo14 folder: safe YAML, every value text, steps 1 and 2 of the order."""
from __future__ import annotations

import ast
import hashlib
import os
import posixpath
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .gaps import GAP, GapError, gaps_line, gaps_path
from .read import Error, Text, YList, YMap, read_yaml
from .view import Cache, cache_text


@dataclass
class Field:
    """One allowed field: kind converts text, `many` lets one value stand for a list."""

    name: str
    kind: str
    required: bool = False
    many: bool = False
    nested: str | None = None


@dataclass
class Config:
    """The .lekalo14 folder, read and lifted to the newest format."""

    root: Path
    folder: Path
    format: int = 1
    patterns: dict[str, dict] = field(default_factory=dict)
    ignore: list[dict] = field(default_factory=list)
    exceptions: dict[str, dict[str, tuple]] = field(default_factory=dict)
    debt: dict[str, dict[str, tuple]] = field(default_factory=dict)
    profile: str = "soft"
    timeout: int = 60
    system_folder: Path | None = None
    system_only: bool = False
    system_names: set[str] = field(default_factory=set)
    pattern_list: list[dict] = field(default_factory=list)
    todo_errors: list[Error] = field(default_factory=list)
    errors: list[Error] = field(default_factory=list)
    code_hashes: dict[str, str] = field(default_factory=dict)


FIELDS: dict[str, tuple[Field, ...]] = {
    "project": (
        Field("format", "int", required=True),
        Field("profile", "profile"),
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
ZONE_FIELDS = PLACE_FIELDS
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
SYSTEM_DIR = Path(__file__).resolve().parent / ".lekalo14"
LIFT: dict[int, object] = {}


def config_read(folder: Path, cache: Cache | None = None) -> tuple[Config | None, list[Error]]:
    """Read the system folder and one project folder with the same reader."""
    cache = cache or Cache()
    root = Path(folder)
    project_root = root.parent if (root / "project.yaml").is_file() else root
    shadow = _shadow_error(project_root)
    config, errors = _config_read(root, cache)
    if shadow is not None:
        errors = [shadow] + errors
    return config, errors


def resolve_imports(top: Path, root: Path, folder: Path, errors: list[Error],
                    imported: set[str] | None = None) -> list[tuple[str, object, str, int]]:
    """Read one top pattern file and its imports as (name, body, file, line).

    Search: resolve imports, import patterns, top pattern file.
    """
    if imported is None:
        imported = set()
    rel_top = _rel_raw(root, top)
    if not top.is_file() or top.is_symlink():
        return []
    value = _read_pattern_yaml(top, root, errors)
    if value is None:
        return []
    if not isinstance(value, YMap):
        errors.append(Error(rel_top, 1, "patterns", "a mapping of patterns",
                            "write one pattern per key"))
        return []
    entries: list[tuple[str, object, str, int]] = []
    if "import" in value:
        _read_import_list(value["import"], value.key_lines.get("import", value.line),
                          root, folder, errors, entries, imported)
    for name, definition in value.items():
        if str(name) == "import":
            continue
        entries.append((str(name), definition, rel_top,
                        value.key_lines.get(name, value.line)))
    return entries


def _shadow_error(root: Path) -> Error | None:
    """A folder or file named lekalo14 in the project root, not the running package."""
    package = Path(__file__).resolve().parent
    folder = root / "lekalo14"
    if (folder.exists() or folder.is_symlink()) and folder.resolve() != package:
        return Error("lekalo14/", 1, "lekalo14",
                     "a folder of the project stands in place of the installed lekalo14",
                     "rename or remove it, and start the check by the command lekalo14")
    file = root / "lekalo14.py"
    if (file.exists() or file.is_symlink()) and file.resolve() != package / "__init__.py":
        return Error("lekalo14.py", 1, "lekalo14",
                     "a file of the project stands in place of the installed lekalo14",
                     "rename or remove it, and start the check by the command lekalo14")
    return None


def _config_read(folder: Path, cache: Cache) -> tuple[Config | None, list[Error]]:
    """Read the system folder and one project folder with the same reader."""
    root = Path(folder)
    if (root / "project.yaml").is_file():
        folder_path, project_root = root, root.parent
    elif (root / ".lekalo14" / "project.yaml").is_file():
        folder_path, project_root = root / ".lekalo14", root
    else:
        error = Error(str(folder), 1, "project", "a .lekalo14/project.yaml file",
                      "run lekalo14 init or add the folder")
        return None, [error]
    system: Config | None = None
    system_errors: list[Error] = []
    if SYSTEM_DIR.is_dir():
        system, system_errors = _read_folder(SYSTEM_DIR.parent, SYSTEM_DIR, "system",
                                             validate=False, cache=cache)
    if system is not None and SYSTEM_DIR.resolve() == folder_path.resolve():
        system.root, system.folder = project_root, folder_path
        system.system_only = True
        _check_validators(system, project_root, system_errors, cache, "system")
        _check_helpers(system, project_root, system_errors, cache)
        return system, system_errors
    project, project_errors = _read_folder(project_root, folder_path, "project", cache=cache)
    if project is None:
        return None, system_errors + project_errors
    errors = system_errors + project_errors
    if system is not None:
        conflicts = [name for name in project.patterns if name in system.patterns]
        for name in conflicts:
            pattern = project.patterns[name]
            errors.append(Error(pattern["file"], pattern["line"], name,
                                f"a project pattern name different from the system pattern {name!r}",
                                "rename the project pattern"))
        config = _merge_configs(system, project, project_root, folder_path)
        config.errors = errors
        return config, errors
    project.pattern_list = list(project.patterns.values())
    project.system_folder = SYSTEM_DIR
    return project, errors


def _merge_configs(system: Config, project: Config, root: Path, folder: Path) -> Config:
    """One ordered list: every system pattern first, then every project pattern."""
    config = Config(root=root, folder=folder, format=project.format,
                    profile=project.profile, timeout=project.timeout,
                    ignore=project.ignore, exceptions=project.exceptions,
                    debt=project.debt, system_folder=SYSTEM_DIR,
                    todo_errors=system.todo_errors + project.todo_errors,
                    code_hashes=project.code_hashes)
    config.system_names = set(system.patterns)
    config.pattern_list = list(system.patterns.values()) + list(project.patterns.values())
    for pattern in config.pattern_list:
        config.patterns[pattern["name"]] = pattern
    return config


def _read_folder(root: Path, folder: Path, origin: str = "project",
                 validate: bool = True, cache: Cache | None = None) -> tuple[Config | None, list[Error]]:
    errors: list[Error] = _symlink_errors(root, folder)
    raw: dict[str, object] = {}
    pattern_sources, read_files, top_ok = _read_sources(root, folder, errors, raw)
    _check_entries(root, folder, errors)
    _check_unread(root, folder, errors, read_files)
    if not pattern_sources and not top_ok:
        if not errors:
            errors.append(Error(_rel(root, folder / "patterns.yaml"), 1, "patterns",
                                "at least one pattern", "add patterns.yaml or patterns/<topic>.yaml"))
        return None, errors
    if errors and not raw.get("project.yaml"):
        return None, errors
    return _build_config(root, folder, raw, pattern_sources, errors, origin, validate,
                         cache or Cache())


def _read_pattern_yaml(path: Path, root: Path, errors: list[Error]):
    """Read one YAML file and name its errors by the path inside the project."""
    value, file_errors = read_yaml(path)
    rel = _rel_raw(root, path)
    for error in file_errors:
        error.file = rel
    errors.extend(file_errors)
    return value


def _read_sources(root: Path, folder: Path, errors: list[Error],
                  raw: dict[str, object]) -> tuple[list[tuple[str, object, str, int]], set[str], bool]:
    """Read project, exceptions, debt and patterns into raw values and real places."""
    for name in ("project.yaml", "exceptions.yaml", "debt.yaml"):
        path = folder / name
        if path.is_file() and not path.is_symlink():
            value = _read_pattern_yaml(path, root, errors)
            if value is not None:
                raw[name] = value
    pattern_sources: list[tuple[str, object, str, int]] = []
    read_files: set[str] = set()
    top = folder / "patterns.yaml"
    top_exists = top.exists() or top.is_symlink()
    top_ok = False
    if top.is_file() and not top.is_symlink():
        read_files.add(".lekalo14/patterns.yaml")
        imported: set[str] = set()
        before = len(errors)
        pattern_sources.extend(resolve_imports(top, root, folder, errors, imported))
        top_ok = len(errors) == before
        read_files.update(f".lekalo14/{rel}" for rel in imported)
    patterns_dir = folder / "patterns"
    if patterns_dir.is_dir() and not patterns_dir.is_symlink() and not top_exists:
        for path in sorted(patterns_dir.glob("*.yaml")):
            if path.is_symlink():
                continue
            rel = _rel_raw(root, path)
            read_files.add(rel)
            value = _read_pattern_yaml(path, root, errors)
            if value is None:
                continue
            if not isinstance(value, YMap):
                errors.append(Error(rel, 1, "patterns", "a mapping of patterns",
                                    "write one pattern per key"))
                continue
            pattern_sources.extend(_pattern_entries(value, rel, errors))
    return pattern_sources, read_files, top_ok


def _pattern_entries(value: YMap, file: str, errors: list[Error]) -> list[tuple[str, object, str, int]]:
    """The patterns of a file that is not patterns.yaml; import is a reserved word."""
    entries: list[tuple[str, object, str, int]] = []
    for name, definition in value.items():
        line = value.key_lines.get(name, value.line)
        if str(name) == "import":
            errors.append(Error(file, line, "import",
                                "a pattern name other than the reserved word import",
                                "rename the pattern; import belongs only in patterns.yaml"))
            continue
        entries.append((str(name), definition, file, line))
    return entries


def _read_import_list(value, line: int, root: Path, folder: Path,
                      errors: list[Error], entries: list[tuple[str, object, str, int]],
                      imported: set[str]) -> None:
    """Validate the import list and read every imported pattern file."""
    if not isinstance(value, YList) or not value:
        errors.append(Error(_rel_raw(root, folder / "patterns.yaml"), line, "import",
                            "a list of one or more texts",
                            "write import: with one path per line under it"))
        return
    items: list[tuple[str, int]] = []
    for item in value:
        item_line = _line_of(item)
        if not isinstance(item, str):
            errors.append(Error(_rel_raw(root, folder / "patterns.yaml"), item_line, "import",
                                "a text path", "write the path as text"))
            continue
        items.append((str(item), item_line))
    seen: set[str] = set()
    for text, item_line in sorted(items):
        rel, path_errors = _import_path_errors(text, root, folder)
        if path_errors:
            for expected, fix in path_errors:
                errors.append(Error(_rel_raw(root, folder / "patterns.yaml"), item_line,
                                    "import", expected, fix))
            continue
        if rel in seen:
            errors.append(Error(_rel_raw(root, folder / "patterns.yaml"), item_line, "import",
                                "one import of each file; the same file is listed twice",
                                "remove the repeated import"))
            continue
        seen.add(rel)
        imported.add(rel)
        path = folder / rel
        before = len(errors)
        value = _read_pattern_yaml(path, root, errors)
        if value is None:
            if len(errors) == before:
                errors.append(Error(_rel_raw(root, path), 1, "patterns", "at least one pattern",
                                    "add a pattern or remove the import"))
            continue
        if not isinstance(value, YMap):
            errors.append(Error(_rel_raw(root, path), 1, "patterns", "a mapping of patterns",
                                "write one pattern per key"))
            continue
        pattern_keys = [key for key in value if str(key) != "import"]
        if "import" in value:
            errors.append(Error(_rel_raw(root, path),
                                value.key_lines.get("import", value.line), "import",
                                "patterns, not import: an imported file may not import",
                                "move the patterns here; patterns.yaml is the one table of contents"))
        if not pattern_keys:
            errors.append(Error(_rel_raw(root, path), 1, "patterns", "at least one pattern",
                                "add a pattern or remove the import"))
        for name, definition in value.items():
            if str(name) == "import":
                continue
            entries.append((str(name), definition, _rel_raw(root, path),
                            value.key_lines.get(name, value.line)))


def _import_path_errors(text: str, root: Path, folder: Path) -> tuple[str, list[tuple[str, str]]]:
    """The normalized path inside .lekalo14 and every reason the import path is wrong."""
    if text.startswith("/"):
        return "", [(f"a path counted from .lekalo14/, not the absolute path {text!r}",
                     "write a relative path inside .lekalo14, for example payment/patterns.yaml")]
    if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", text):
        return "", [(f"a path inside .lekalo14, not the address {text!r}",
                     "write a relative path inside .lekalo14, for example payment/patterns.yaml")]
    if "\\" in text:
        return "", [(f"a path with / between folders, not the backslash in {text!r}",
                     "write / between folders")]
    if any(char in text for char in "*{}"):
        return "", [(f"a plain path without a gap or star: {text!r}",
                     "name one file, for example payment/patterns.yaml")]
    parts = text.split("/")
    if ".." in parts:
        return "", [(f"a path that stays inside .lekalo14, not {text!r}",
                     "remove the .. part")]
    if any(part == "" for part in parts):
        return "", [(f"a path without an empty part: {text!r}",
                     "write one / between folders")]
    if not text.endswith(".yaml"):
        return "", [(f"a path that ends with .yaml, not {text!r}",
                     "name the file with .yaml at the end")]
    rel = posixpath.normpath(text)
    known = {"patterns.yaml", "project.yaml", "exceptions.yaml", "debt.yaml"}
    if rel in known:
        return "", [(f"a pattern file other than {rel!r}",
                     f"import a file with patterns, not {rel}")]
    if rel.startswith("validators/") or rel.startswith("helpers/"):
        return "", [(f"a pattern file outside validators/ and helpers/, not {rel!r}",
                     "move the patterns out of validators/ or helpers/")]
    path = folder / rel
    current = folder
    for part in rel.split("/"):
        current = current / part
        if current.is_symlink():
            return "", [(f"a path with no symbolic link on the way, not {rel!r}",
                         "replace the link with a regular file or folder")]
    if not path.is_file():
        return "", [(f"a file at .lekalo14/{rel}",
                     f"create .lekalo14/{rel} or remove the import")]
    return rel, []


def _check_entries(root: Path, folder: Path, errors: list[Error]) -> None:
    """Only the files and folders of the contract may sit in .lekalo14."""
    allowed_files = {"project.yaml", "patterns.yaml", "exceptions.yaml", "debt.yaml"}
    allowed_dirs = {"patterns", "validators", "helpers"}
    for entry in sorted(folder.iterdir(), key=lambda p: p.name):
        if entry.is_symlink():
            continue
        if entry.name == "shared" and entry.is_dir():
            errors.append(Error(_rel(root, entry), 1, "lekalo14",
                                "no .lekalo14/shared", "copy the pattern into the project"))
            continue
        if entry.is_file() and entry.name in allowed_files:
            continue
        if entry.is_dir() and entry.name in allowed_dirs:
            if entry.name == "patterns":
                _check_pattern_entries(root, entry, errors)
            continue
        if entry.is_dir() and any(path.suffix == ".yaml" for path in entry.rglob("*")
                                  if path.is_file() and not path.is_symlink()):
            continue
        if entry.is_file() and entry.name in REMOVED_FILES:
            expected, fix = REMOVED_FILES[entry.name]
            errors.append(Error(_rel(root, entry), 1, "lekalo14", expected, fix))
            continue
        errors.append(Error(_rel(root, entry), 1, "lekalo14",
                            "only the files of the contract in .lekalo14",
                            "move it out or name it as the contract says"))


def _check_pattern_entries(root: Path, folder: Path, errors: list[Error]) -> None:
    """Only .lekalo14/patterns/<topic>.yaml is read; non-yaml entries are errors."""
    for path in sorted(folder.rglob("*")):
        if path.is_dir() or path.is_symlink():
            continue
        if path.parent == folder and path.suffix == ".yaml":
            continue
        if path.suffix == ".yaml":
            continue
        errors.append(Error(_rel(root, path), 1, "patterns",
                            "only patterns/<topic>.yaml",
                            "move it out or name it as patterns/<topic>.yaml"))


def _check_unread(root: Path, folder: Path, errors: list[Error], read_files: set[str]) -> None:
    """A YAML file nobody reads is an error: no rule may lie there unread."""
    known = {".lekalo14/project.yaml", ".lekalo14/patterns.yaml",
             ".lekalo14/exceptions.yaml", ".lekalo14/debt.yaml"}
    for base, dirs, files in os.walk(folder, followlinks=False):
        dirs[:] = sorted(name for name in dirs if not (Path(base) / name).is_symlink())
        for name in sorted(files):
            path = Path(base) / name
            if path.is_symlink() or path.suffix != ".yaml":
                continue
            rel = _rel_raw(root, path)
            if rel in known or rel in read_files:
                continue
            errors.append(Error(rel, 1, "patterns",
                                "nobody reads it; import it or remove it",
                                "import it in .lekalo14/patterns.yaml or remove the file"))


def _build_config(root: Path, folder: Path, raw: dict[str, object],
                  pattern_sources, errors: list[Error],
                  origin: str = "project",
                  validate: bool = True,
                  cache: Cache | None = None) -> tuple[Config | None, list[Error]]:
    """Read the raw values into a Config and finish the two steps."""
    config = Config(root=root, folder=folder)
    if "project.yaml" in raw:
        config, project_errors = _read_project(config, raw["project.yaml"], root)
        errors = errors + project_errors
        if project_errors:
            return None, errors
    config, errors = _read_patterns(config, pattern_sources, root, errors, origin, validate,
                                     cache or Cache())
    if "exceptions.yaml" in raw:
        config, errors = _read_keyed(config, "exceptions", raw["exceptions.yaml"], root, errors)
    if "debt.yaml" in raw:
        config, errors = _read_keyed(config, "debt", raw["debt.yaml"], root, errors)
    if config.format != NEWEST_FORMAT:
        return None, errors
    if errors:
        return config, errors
    return _step2(config, root, errors)


def _symlink_errors(root: Path, folder: Path) -> list[Error]:
    """Every symlink inside .lekalo14 is an error: a link can point outside the project."""
    errors: list[Error] = []
    if folder.is_symlink():
        errors.append(Error(_rel_raw(root, folder), 1, "lekalo14",
                            "no symlink in .lekalo14", "replace it with a regular file or folder"))
        return errors
    if not folder.is_dir():
        return errors
    for base, dirs, files in os.walk(folder, followlinks=False):
        for name in sorted(dirs + files):
            path = Path(base) / name
            if path.is_symlink():
                errors.append(Error(_rel_raw(root, path), 1, "lekalo14",
                                    "no symlink in .lekalo14",
                                    "replace it with a regular file or folder"))
        dirs[:] = [name for name in dirs if not (Path(base) / name).is_symlink()]
    return errors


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
    def one_letter(a: str, b: str) -> bool:
        if abs(len(a) - len(b)) > 1:
            return False
        if len(a) == len(b):
            differences = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
            if len(differences) == 1:
                return True
            if len(differences) == 2 and differences[1] == differences[0] + 1:
                i = differences[0]
                return a[i] == b[i + 1] and a[i + 1] == b[i]
            return False
        short, long_ = (a, b) if len(a) < len(b) else (b, a)
        return _deletion(short, long_)
    def _deletion(short: str, long_: str) -> bool:
        i = j = skipped = 0
        while i < len(short) and j < len(long_):
            if short[i] == long_[j]:
                i += 1
                j += 1
            elif skipped:
                return False
            else:
                skipped = True
                j += 1
        return True
    close = [c for c in sorted(candidates) if one_letter(name, c)]
    if close:
        return close[0]
    good = [c for c in sorted(candidates)
            if c.startswith(name) or name.startswith(c)]
    return good[0] if good else None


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


def _old_field(key: str, value, file: str, line: int, name: str,
               context: str = "pattern") -> Error:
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
            line = value.key_lines.get(key, value.line)
            errors.append(_old_field(key, value[key], file, line, prefix or context, context))
            old_seen.add(key)
            continue
        if key in known:
            continue
        line = value.key_lines.get(key, value.line)
        if key in OLD_GONE or key in ("why", "never", "check", "contain", "not_contain", "docstring"):
            errors.append(_old_field(key, value[key], file, line, prefix or context, context))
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
    if kind == "path":
        if not isinstance(value, str):
            errors.append(Error(file, line, "value", "a path", "write one path, or a list of paths"))
            return None
        try:
            return gaps_path(str(value))
        except GapError as exc:
            errors.append(Error(file, line, "value", str(exc), "fix the path"))
            return None
    if kind == "line":
        if not isinstance(value, str):
            errors.append(Error(file, line, "value", "a line", "write the line in quotes"))
            return None
        try:
            return gaps_line(str(value))
        except GapError as exc:
            errors.append(Error(file, line, "value", str(exc), "fix the line"))
            return None
    return value


def _line_of(value) -> int:
    return getattr(value, "line", 1)


def _read_project(config: Config, value, root: Path):
    file = _rel(root, config.folder / "project.yaml")
    errors: list[Error] = []
    if not isinstance(value, YMap):
        return config, [Error(file, 1, "project", "a mapping", "write fields under project.yaml")]
    _check_fields(value, "project", file, errors)
    fmt = _kind(value.get("format"), "int", file,
                value.key_lines.get("format", value.line), errors)
    if isinstance(fmt, int):
        config.format = fmt
        if fmt < 1:
            errors.append(Error(file, value.key_lines.get("format", value.line), "format",
                                "format 1 or newer", "write format: 1"))
        elif fmt > NEWEST_FORMAT:
            errors.append(Error(file, value.key_lines.get("format", value.line), "format",
                                f"a package that knows format {fmt}",
                                f"update the package: it knows format {NEWEST_FORMAT}"))
    if "profile" in value:
        got = _kind(value.get("profile"), "profile", file,
                    value.key_lines.get("profile", value.line), errors)
        if got is not None:
            config.profile = got
    if "timeout" in value:
        got = _kind(value.get("timeout"), "int", file,
                    value.key_lines.get("timeout", value.line), errors)
        if got is not None and got > 0:
            config.timeout = got
        elif got is not None:
            errors.append(Error(file, value.key_lines.get("timeout", value.line), "timeout",
                                "a positive whole number of seconds", "write timeout: 60"))
    if "ignore" in value:
        for entry in _as_list(value["ignore"]):
            if not isinstance(entry, YMap):
                errors.append(Error(file, _line_of(entry), "ignore",
                                    "a mapping with files and description",
                                    "write one mapping per ignore"))
                continue
            _check_fields(entry, "ignore", file, errors)
            files = []
            for item in _as_list(entry.get("files", [])):
                got = _kind(item, "path", file, _line_of(item), errors)
                if got is not None:
                    files.append(got)
            description = entry.get("description")
            config.ignore.append({"files": files,
                                  "description": str(description) if description is not None else "",
                                  "line": entry.line})
    return config, errors


def _convert_pattern(name: str, value, file: str, root: Path, errors: list[Error],
                     builtin: bool = False, line: int | None = None) -> dict | None:
    if not isinstance(value, YMap):
        errors.append(Error(file, 1, name, "a mapping of fields",
                            "write description, files and what the files contain"))
        return None
    _check_fields(value, "pattern", file, errors, prefix=name)
    description = str(value.get("description", ""))
    out: dict = {"name": name, "description": description, "file": file,
                 "line": line if line is not None else value.line,
                 "requirements": [], "builtin": builtin, "todo_errors": []}
    out["files"], out["except"] = _pattern_paths(name, value, file, errors)
    _pattern_places(name, value, file, errors, out)
    out["validators"] = _validator_asks(value.get("validators"), file, name, errors) if "validators" in value else []
    if "TODO" in description:
        out["todo_errors"].append(Error(file, value.key_lines.get("description", value.line), name,
                                        "the entity which this pattern describes",
                                        "write: description: One command of the app",
                                        soft=True, category="patterns"))
    return out


def _pattern_paths(name: str, value, file: str, errors: list[Error]):
    """The files and except paths of one pattern."""
    files = []
    for item in _as_list(value.get("files")) if "files" in value else []:
        got = _kind(item, "path", file, _line_of(item), errors)
        if got is not None:
            files.append(got)
    if "files" in value and not files and not errors:
        errors.append(Error(file, value.key_lines.get("files", value.line), name,
                            "at least one path", "write files: ..."))
    excepts = []
    for item in _as_list(value.get("except")) if "except" in value else []:
        got = _kind(item, "path", file, _line_of(item), errors)
        if got is not None:
            excepts.append(got)
    return files, excepts


def _pattern_places(name: str, value, file: str, errors: list[Error], out: dict) -> None:
    """The comment, code, text and anywhere lines of one pattern."""
    for place in PLACE_FIELDS:
        sub = value.get(place)
        if sub is None:
            continue
        if not isinstance(sub, YMap):
            errors.append(Error(file, _line_of(sub), name,
                                f"a mapping with contain or not_contain for {place}",
                                f"write it as: {place}:\n    contain: {_show(sub)}"))
            continue
        _check_fields(sub, "place", file, errors, prefix=name)
        for key, never in (("contain", False), ("not_contain", True)):
            if key not in sub:
                continue
            for item in _as_list(sub.get(key)):
                if isinstance(item, YMap):
                    field, val = next(iter(item.items()), ("", ""))
                    errors.append(Error(file, _line_of(item), name,
                                        f"a line, not a table {field!r}",
                                        f'write it in quotes: "{field}: {val}"'))
                    continue
                got = _kind(item, "line", file, _line_of(item), errors)
                if got is not None:
                    out["requirements"].append({"place": place, "gap": got, "never": never,
                                                "line": _line_of(item)})


def _validator_asks(value, file: str, name: str, errors: list[Error]) -> list[dict]:
    """One ask per validator entry: its name, its settings and the YAML line it came from."""
    out: list[dict] = []
    seen: set[tuple[str, tuple[tuple[str, str], ...]]] = set()
    for item in _as_list(value):
        line = _line_of(item)
        if isinstance(item, str):
            word, settings = item, {}
        elif isinstance(item, YMap) and len(item) == 1:
            (word, raw_settings), = item.items()
            word = str(word)
            settings = _setting_values(raw_settings, file, name, line, errors)
            if settings is None:
                continue
        else:
            errors.append(Error(file, line, name,
                                "a validator name, or one name with its settings",
                                "write: validators: [name] or validators: [{name: {setting: text}}]"))
            continue
        if word.startswith("internal."):
            bare = word[len("internal."):]
            if not re.fullmatch(r"[a-z][a-z0-9_]*", bare):
                errors.append(Error(file, line, name, "internal.<name>: letters a-z, digits, _",
                                    "write the name of a built-in validator"))
                continue
            available = sorted(path.stem for path in SYSTEM_DIR.joinpath("validators").glob("*.py")) \
                if SYSTEM_DIR.is_dir() else []
            if bare not in available:
                errors.append(Error(file, line, name,
                                    f"an internal validator: {', '.join(available) or 'none'}",
                                    f"write one of: {', '.join(available)}"))
                continue
        elif not _validator_name_ok(word):
            _validator_name_error(word, file, name, line, errors)
            continue
        key = (word, tuple(sorted(settings.items())))
        if key not in seen:
            seen.add(key)
            out.append({"name": word, "settings": settings, "line": line})
    return out


def _setting_values(raw, file: str, name: str, line: int, errors: list[Error]):
    """The settings of one validator ask: texts, non-empty, or None when one is wrong."""
    if not isinstance(raw, YMap):
        errors.append(Error(file, line, name, "settings as a mapping of texts",
                            "write: name: {setting: text}"))
        return None
    settings: dict[str, str] = {}
    for key, val in raw.items():
        if not isinstance(val, str) or not val:
            errors.append(Error(file, line, name, f"a text setting {str(key)!r}",
                                "write the setting as a non-empty text"))
            return None
        settings[str(key)] = str(val)
    return settings


def _read_patterns(config: Config, sources, root: Path, errors: list[Error],
                   origin: str = "project", validate: bool = True,
                   cache: Cache | None = None):
    for name, definition, file, line in sources:
        if name in config.patterns:
            first = config.patterns[name]
            errors.append(Error(file, line, name,
                                f"one definition per pattern; {name} already stands in "
                                f"{first['file']}:{first['line']}",
                                "keep one pattern of this name"))
            continue
        converted = _convert_pattern(name, definition, file, root, errors,
                                     builtin=(origin == "system"), line=line)
        if converted is not None:
            config.patterns[name] = converted
            config.todo_errors.extend(converted.pop("todo_errors", []))
    if validate:
        cache = cache or Cache()
        _check_validators(config, root, errors, cache, origin)
        _check_helpers(config, root, errors, cache)
    return config, errors


def _code_hash(kind: str, text: str) -> str:
    """Hash code text, ignoring which helper folder its imports name."""
    if kind == "validators":
        text = re.sub(r"(from\s+\.+helpers)(?:\.[A-Za-z0-9_]+)*(\s+import\s+)",
                      r"\1\2", text)
        text = re.sub(r"helpers(?:\.[A-Za-z0-9_]+)+",
                      lambda match: "helpers." + match.group(0).rsplit(".", 1)[-1], text)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _check_validators(config: Config, root: Path, errors: list[Error], cache: Cache,
                      origin: str = "project"):
    folder = config.folder / "validators"
    for name, pattern in config.patterns.items():
        if pattern.get("builtin"):
            continue
        for ask in pattern.get("validators", []):
            validator = ask["name"]
            if validator.startswith("internal."):
                _check_settings(pattern, ask, root, errors, cache)
                continue
            if _link_on_way(folder, f"{validator}.py"):
                errors.append(Error(pattern["file"], ask["line"], name,
                                    "a validator file that is not a symbolic link",
                                    "replace the link with the validator file"))
                continue
            path = folder / f"{validator}.py"
            if not path.is_file():
                found = _nested_code(folder, validator)
                if found:
                    listed = ", ".join(found)
                    errors.append(Error(pattern["file"], ask["line"], name,
                                        f"a validator .lekalo14/validators/{found[0]}.py",
                                        f"write the full path in validators: [{listed}]"))
                else:
                    errors.append(Error(pattern["file"], pattern["line"], name,
                                        f"a validator .lekalo14/validators/{validator}.py",
                                        "write it, or remove the name from validators"))
                continue
            _check_settings(pattern, ask, root, errors, cache)
    if folder.is_dir():
        for path in sorted(folder.rglob("*")):
            if path.is_dir() or path.is_symlink():
                continue
            rel = _rel(root, path)
            rel_id = path.relative_to(folder).with_suffix("").as_posix()
            if path.name == "__init__.py":
                errors.append(Error(rel, 1, "validators", "no __init__.py in validators",
                                    "remove it: validators are loaded one file at a time"))
            elif path.suffix != ".py":
                errors.append(Error(rel, 1, "validators", "copies named <name>.py",
                                    "remove it or rename it"))
            else:
                _check_validator_file(path, rel, rel_id, errors, root, cache,
                                      probe=(origin == "system"),
                                      timeout=config.timeout)
                text, _error = cache_text(cache, root, rel)
                if text is not None:
                    config.code_hashes[f"validators/{rel_id}.py"] = _code_hash(
                        "validators", text)


def _validator_name_ok(word: str) -> bool:
    """A validator name is one or more lowercase names separated by single slashes."""
    parts = word.split("/")
    return bool(parts) and all(re.fullmatch(r"[a-z][a-z0-9_]*", part) for part in parts)


def _validator_name_error(word: str, file: str, name: str, line: int,
                          errors: list[Error]) -> None:
    """One wrong validator path says what shape is allowed and how to repair it."""
    if word.endswith(".py"):
        errors.append(Error(file, line, name, "a validator name without .py",
                            f"write {word[:-3]!r} without the suffix"))
    elif word.startswith("/") or "\\" in word:
        errors.append(Error(file, line, name,
                            f"a validator path inside .lekalo14/validators, not {word!r}",
                            "write a relative path from .lekalo14/validators"))
    elif any(part in ("", ".", "..") for part in word.split("/")):
        errors.append(Error(file, line, name,
                            f"a validator path inside .lekalo14/validators, not {word!r}",
                            "write a relative path without .. or an empty folder"))
    elif any(char in word for char in "*{}?"):
        errors.append(Error(file, line, name,
                            f"a validator path without a gap or star: {word!r}",
                            "write one validator file, without * or {}"))
    else:
        errors.append(Error(file, line, name,
                            "a validator name: letters a-z, digits, _, and folders with /",
                            "write the name of a file in .lekalo14/validators"))


def _link_on_way(folder: Path, rel: str) -> bool:
    """Whether any part of a path under folder is a symbolic link."""
    current = folder
    for part in rel.split("/"):
        current = current / part
        if current.is_symlink():
            return True
    return False


def _nested_code(folder: Path, word: str) -> list[str]:
    """Relative code names in subfolders whose last part is word."""
    if "/" in word or not folder.is_dir():
        return []
    found = []
    for path in sorted(folder.rglob("*.py")):
        if path.is_symlink():
            continue
        rel = path.relative_to(folder).with_suffix("").as_posix()
        if "/" in rel and rel.rsplit("/", 1)[1] == word:
            found.append(rel)
    return found


def _check_settings(pattern: dict, ask: dict, root: Path, errors: list[Error],
                    cache: Cache) -> None:
    """The settings of one ask fit the validator's function and the pattern's gaps."""
    full = ask["name"]
    bare = full.removeprefix("internal.")
    function = bare.rsplit("/", 1)[-1]
    if full.startswith("internal."):
        try:
            text = (SYSTEM_DIR / "validators" / f"{bare}.py").read_text(encoding="utf-8")
        except OSError:
            return
    else:
        text, _error = cache_text(cache, root, f".lekalo14/validators/{full}.py")
        if text is None:
            return
    params, has_kwargs = _function_params(text, function)
    if params is None:
        return
    wanted = {name for name, _has_default in params}
    for name, has_default in params:
        if not has_default and name not in ask["settings"]:
            errors.append(Error(pattern["file"], ask["line"], pattern["name"],
                                f"a setting {name!r} for validator {ask['name']}",
                                "write it in the validator settings"))
    if not has_kwargs:
        for key in ask["settings"]:
            if key not in wanted:
                errors.append(Error(pattern["file"], ask["line"], pattern["name"],
                                    f"a setting the validator takes, not {key!r}",
                                    f"write one of: {', '.join(sorted(wanted)) or 'none'}"))
    gaps = _files_gap_names(pattern)
    for value in ask["settings"].values():
        for match in GAP.finditer(value):
            gap = match.group(1)
            if gap is not None and gap.rstrip("?") not in gaps:
                errors.append(Error(pattern["file"], ask["line"], pattern["name"],
                                    f"a gap from the pattern's files, not {gap!r}",
                                    "use a gap of files, or {value} for the found value"))


def _function_params(text: str, name: str):
    """The parameters of one function from its source, minus `file`, and whether it takes `**settings`."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return None, False
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            params = []
            positional = list(node.args.posonlyargs) + list(node.args.args)
            defaults = [None] * (len(positional) - len(node.args.defaults)) + list(node.args.defaults)
            for index, arg in enumerate(positional):
                if index == 0:
                    continue
                params.append((arg.arg, defaults[index] is not None))
            for arg, default in zip(node.args.kwonlyargs, node.args.kw_defaults):
                params.append((arg.arg, default is not None))
            if node.args.kwarg:
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Subscript) and isinstance(sub.value, ast.Name) \
                            and sub.value.id == node.args.kwarg.arg \
                            and isinstance(sub.slice, ast.Constant) \
                            and isinstance(sub.slice.value, str):
                        if (sub.slice.value, False) not in params:
                            params.append((sub.slice.value, False))
            return params, node.args.kwarg is not None
    return None, False


def _files_gap_names(pattern: dict) -> set[str]:
    """The gap names every files path of one pattern remembers, plus {value}."""
    allowed: set[str] | None = None
    for gap in pattern.get("files", []):
        names = set(gap.names)
        allowed = names if allowed is None else allowed & names
    return (allowed or set()) | {"value"}


def _check_helpers(config: Config, root: Path, errors: list[Error], cache: Cache):
    folder = config.folder / "helpers"
    if not folder.is_dir():
        return
    for path in sorted(folder.rglob("*")):
        if path.is_dir() or path.is_symlink():
            continue
        rel = _rel(root, path)
        rel_id = path.relative_to(folder).with_suffix("").as_posix()
        if path.name == "__init__.py":
            errors.append(Error(rel, 1, "helpers", "no __init__.py in helpers",
                                "remove it: helpers are loaded one file at a time"))
        elif path.suffix != ".py":
            errors.append(Error(rel, 1, "helpers", "copies named <name>.py",
                                "remove it or rename it"))
        else:
            _check_helper_file(path, rel, rel_id, errors, root, cache)
            text, _error = cache_text(cache, root, rel)
            if text is not None:
                config.code_hashes[f"helpers/{rel_id}.py"] = _code_hash(
                    "helpers", text)


def _check_validator_file(path: Path, rel: str, name: str, errors: list[Error],
                          root: Path, cache: Cache, probe: bool = True,
                          timeout: int = 60):
    text, error = cache_text(cache, root, rel)
    if text is None:
        errors.append(error or Error(rel, 1, name, "a validator file that loads",
                                     "make the file readable"))
        return
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        errors.append(Error(rel, 1, name, "a validator file that loads",
                            f"fix the syntax ({type(exc).__name__})"))
        return
    function = name.rsplit("/", 1)[-1]
    public = [node.name for node in tree.body
              if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
              and not node.name.startswith("_")]
    if function not in public:
        errors.append(Error(rel, 1, name, f"the function {function} written in {rel}",
                            "write the function here, not an imported name"))
        return
    if public != [function]:
        errors.append(Error(rel, 1, name, f"one function {function} in {rel}",
                            "keep only the named function here; prefix private ones with _"))
        return
    samples, bad_error, bad_line = _bad_from_tree(tree)
    if bad_error is not None:
        errors.append(Error(rel, bad_line, name, bad_error,
                            "write BAD = 'text', BAD = ['one', 'two'] or BAD = {'path': 'text'}"))
        return
    node = next(item for item in tree.body
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name == function)
    if ast.get_docstring(node) is None or not ast.get_docstring(node).strip():
        errors.append(Error(rel, 1, name, "a docstring as the reason",
                            "write the reason as the function docstring"))
    if probe:
        from .runner import probe_validator
        errors.extend(probe_validator(root, name, samples, rel, timeout,
                                      isolation=cache.isolation))


def _check_helper_file(path: Path, rel: str, name: str, errors: list[Error],
                       root: Path, cache: Cache):
    text, error = cache_text(cache, root, rel)
    if text is None:
        errors.append(error or Error(rel, 1, name, "a helper file that loads",
                                     "make the file readable"))
        return
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        errors.append(Error(rel, 1, name, "a helper file that loads",
                            f"fix the syntax ({type(exc).__name__})"))
        return
    function = name.rsplit("/", 1)[-1]
    public = [node.name for node in tree.body
              if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
              and not node.name.startswith("_")]
    if function not in public:
        errors.append(Error(rel, 1, name, f"the function {function} written in {rel}",
                            "write the function here, not an imported name"))
        return
    if public != [function]:
        errors.append(Error(rel, 1, name, f"one function {function} in {rel}",
                            "keep only the named function here; prefix private ones with _"))
        return
    node = next(item for item in tree.body
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name == function)
    if ast.get_docstring(node) is None or not ast.get_docstring(node).strip():
        errors.append(Error(rel, 1, name, "a docstring as the reason",
                            "write the reason as the function docstring"))


def bad_literal(text: str) -> tuple[list[tuple[dict, list[tuple[str, str]]]] | None, str | None, int]:
    """Read the BAD literal from validator source without running the file."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return None, "a literal BAD text, a list of texts or a mapping of paths to texts", 1
    return _bad_from_tree(tree)


def _bad_path(value: object) -> bool:
    """A sample path is a relative text path that stays inside its sample root."""
    if not isinstance(value, str) or not value or value.startswith("/"):
        return False
    return ".." not in Path(value).parts


def _bad_mapping(value: dict) -> list[tuple[str, str]] | None:
    """One BAD mapping as (path, text) pairs: only the first file must have a text."""
    if not value:
        return None
    items = list(value.items())
    for index, (key, item) in enumerate(items):
        if not _bad_path(key) or not isinstance(item, str):
            return None
        if index == 0 and not item:
            return None
    return [(str(key), str(item)) for key, item in items]


def _bad_settings(value: object) -> dict | None:
    """One BAD sample's settings: a mapping of texts, or None when one is wrong."""
    if not isinstance(value, dict):
        return None
    settings = {}
    for key, item in value.items():
        if not isinstance(key, str) or not key or not isinstance(item, str) or not item:
            return None
        settings[key] = item
    return settings


def _bad_sample(value: object):
    """One BAD sample as (settings, (path, text) pairs), or None when it is wrong."""
    if isinstance(value, str):
        return ({}, [("sample.txt", value)]) if value else None
    if isinstance(value, dict):
        sample = _bad_mapping(value)
        return ({}, sample) if sample is not None else None
    if isinstance(value, tuple) and len(value) == 2:
        settings = _bad_settings(value[0])
        if settings is None:
            return None
        sample = _bad_sample(value[1])
        if sample is None or sample[0]:
            return None
        return settings, sample[1]
    return None




def _literal_value(node: ast.AST):
    """A literal from the tree: texts, whole numbers, lists, tuples, dicts, texts built by + and *."""
    if isinstance(node, ast.Constant) and isinstance(node.value, (str, int)) \
            and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _literal_value(node.left), _literal_value(node.right)
        if type(left) is str and type(right) is str:
            return left + right
        raise ValueError("BAD adds texts only")
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
        left, right = _literal_value(node.left), _literal_value(node.right)
        if type(left) is str and type(right) is int and right >= 0:
            return left * right
        if type(right) is str and type(left) is int and left >= 0:
            return right * left
        raise ValueError("BAD repeats a text by a whole number only")
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        items = [_literal_value(item) for item in node.elts]
        if isinstance(node, ast.List):
            return items
        if isinstance(node, ast.Tuple):
            return tuple(items)
        return set(items)
    if isinstance(node, ast.Dict):
        return {_literal_value(key): _literal_value(item)
                for key, item in zip(node.keys, node.values)
                if key is not None}
    raise ValueError("BAD is a literal")


def _bad_from_tree(tree: ast.AST) -> tuple[list[tuple[dict, list[tuple[str, str]]]] | None, str | None, int]:
    """The BAD assignment as samples of settings and (path, text) pairs, or its error and line."""
    node = None
    for item in getattr(tree, "body", []):
        if isinstance(item, ast.Assign) and len(item.targets) == 1:
            target = item.targets[0]
            if isinstance(target, ast.Name) and target.id == "BAD":
                node = item
                break
    if node is None:
        return None, "a literal BAD text, a list of texts or a mapping of paths to texts", 1
    try:
        value = _literal_value(node.value)
    except (ValueError, TypeError, RecursionError):
        return None, "a literal BAD text, a list of texts or a mapping of paths to texts", node.lineno
    if isinstance(value, (str, dict)):
        sample = _bad_sample(value)
        if sample is None:
            if isinstance(value, dict):
                return None, "a non-empty BAD mapping of relative paths to texts", node.lineno
            return None, "a non-empty BAD text, a list of texts or a mapping of paths to texts", node.lineno
        return [sample], None, node.lineno
    if isinstance(value, list):
        if not value:
            return None, "a non-empty BAD text, a list of texts or a mapping of paths to texts", node.lineno
        samples = []
        for item in value:
            sample = _bad_sample(item)
            if sample is None:
                if isinstance(item, dict):
                    return None, "a non-empty BAD mapping of relative paths to texts", node.lineno
                return None, "a non-empty BAD text, a list of texts or a mapping of paths to texts", node.lineno
            samples.append(sample)
        return samples, None, node.lineno
    return None, "a BAD text, a list of texts or a mapping of paths to texts", node.lineno
def bad_rest(text: str) -> str | None:
    """The validator source outside its BAD assignment, for sample comparison."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return None
    node = None
    for item in getattr(tree, "body", []):
        if isinstance(item, ast.Assign) and len(item.targets) == 1:
            target = item.targets[0]
            if isinstance(target, ast.Name) and target.id == "BAD":
                node = item
                break
    if node is None:
        return None
    segment = ast.get_source_segment(text, node)
    if segment is None:
        return None
    index = text.find(segment)
    if index < 0:
        return None
    return text[:index] + "<BAD>" + text[index + len(segment):]


def _read_keyed(config: Config, kind: str, value, root: Path, errors: list[Error]):
    file = _rel(root, config.folder / f"{kind}.yaml")
    target = {"exceptions": config.exceptions, "debt": config.debt}[kind]
    if not isinstance(value, YMap):
        errors.append(Error(file, 1, kind, "a mapping of files", "write one file per key"))
        return config, errors
    for path, file_errors in value.items():
        if not isinstance(file_errors, YMap):
            errors.append(Error(file, _line_of(file_errors), str(path), "a mapping of errors",
                                "write error names with a reason or a value"))
            continue
        bucket: dict[str, tuple] = {}
        for error_name, item in file_errors.items():
            line = file_errors.key_lines.get(str(error_name), file_errors.line)
            if kind == "exceptions":
                if not isinstance(item, str) or not str(item).strip():
                    errors.append(Error(file, line, str(path), "a reason",
                                        "write why the error is allowed"))
                    continue
                bucket[str(error_name)] = (str(item), line)
            else:
                if isinstance(item, str) and str(item).strip():
                    bucket[str(error_name)] = (str(item), line)
                else:
                    errors.append(Error(file, line, str(path), "what is wrong",
                                        "write the target or the line"))
        target[str(path)] = bucket
    return config, errors


def _prove(gap) -> bool:
    made = re.sub(r"\{([^{}]*)\}", "x", gap.raw)
    made = made.replace("*", "x")
    if gap.match(made) is None:
        return False
    first_fixed = next((i for i, ch in enumerate(gap.raw)
                        if ch not in "{*}" and not (i > 0 and gap.raw[i - 1] == "{")), None)
    if first_fixed is not None and gap.match(made[:first_fixed] + made[first_fixed + 1:]) is not None:
        return False
    return True


def _step2(config: Config, root: Path, errors: list[Error]):
    while config.format < NEWEST_FORMAT:
        step = LIFT.get(config.format)
        if step is None:
            break
        step(config)
        config.format += 1
    for name, pattern in config.patterns.items():
        if pattern.get("builtin"):
            continue
        for req in pattern["requirements"]:
            if not _prove(req["gap"]):
                errors.append(Error(pattern["file"], req["line"], name,
                                    "a line that proves itself",
                                    "make the line accept a made text and fail without it"))
    return config, errors
