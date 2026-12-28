"""Reading the folder and its imports into raw values and real places."""
from __future__ import annotations

import posixpath
import re
from pathlib import Path

from ..design import DESIGN_FILE
from ..read import Error, YList, YMap, read_yaml
from ..view import Cache, walk_lekalo14
from .base import (CONTRACT_FILES, Config, Reading, REMOVED_FILES, _key_line,
                   _line_of, _link_on_way, _rel, _rel_raw)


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
    value = _read_pattern_map(top, root, errors)
    if value is None:
        return []
    entries: list[tuple[str, object, str, int]] = []
    if "import" in value:
        _read_import_list(value["import"], _key_line(value, "import"),
                          root, folder, errors, entries, imported, rel_top)
    for name, definition in value.items():
        if str(name) == "import":
            continue
        entries.append((str(name), definition, rel_top,
                        _key_line(value, name)))
    return entries

def _shadow_error(root: Path) -> Error | None:
    """A folder or file named lekalo14 in the project root, not the running package."""
    package = Path(__file__).resolve().parent.parent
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
    from . import _run_pipe
    reading = Reading(root=root, folder=folder, raw=raw,
                      pattern_sources=pattern_sources, origin=origin,
                      validate=validate, cache=cache or Cache(),
                      config=Config(root=root, folder=folder), errors=errors)
    reading = _run_pipe(reading)
    return reading.config, reading.errors

def _read_pattern_yaml(path: Path, root: Path, errors: list[Error]):
    """Read one YAML file and name its errors by the path inside the project."""
    value, file_errors = read_yaml(path, _rel_raw(root, path))
    errors.extend(file_errors)
    return value


def _read_pattern_map(path: Path, root: Path, errors: list[Error]) -> YMap | None:
    """Read one YAML file that must be a mapping of patterns; an empty one is None."""
    value = _read_pattern_yaml(path, root, errors)
    if value is None or isinstance(value, YMap):
        return value
    errors.append(Error(_rel_raw(root, path), 1, "patterns", "a mapping of patterns",
                        "write one pattern per key"))
    return None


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
            value = _read_pattern_map(path, root, errors)
            if value is not None:
                pattern_sources.extend(_pattern_entries(value, rel, errors))
    imported = set()
    raw["designs"] = resolve_imports(root / DESIGN_FILE, root, folder, errors, imported)
    read_files.update(f".lekalo14/{rel}" for rel in imported)
    return pattern_sources, read_files, top_ok

def _pattern_entries(value: YMap, file: str, errors: list[Error]) -> list[tuple[str, object, str, int]]:
    """The patterns of a file that is not patterns.yaml; import is a reserved word."""
    entries: list[tuple[str, object, str, int]] = []
    for name, definition in value.items():
        line = _key_line(value, name)
        if str(name) == "import":
            errors.append(Error(file, line, "import",
                                "a pattern name other than the reserved word import",
                                "rename the pattern; import belongs only in patterns.yaml"))
            continue
        entries.append((str(name), definition, file, line))
    return entries


def _read_import_list(value, line: int, root: Path, folder: Path,
                      errors: list[Error], entries: list[tuple[str, object, str, int]],
                      imported: set[str], top: str) -> None:
    """Validate the import list and read every imported pattern file."""
    if not isinstance(value, YList) or not value:
        errors.append(Error(top, line, "import",
                            "a list of one or more texts",
                            "write import: with one path per line under it"))
        return
    items: list[tuple[str, int]] = []
    for item in value:
        item_line = _line_of(item)
        if not isinstance(item, str):
            errors.append(Error(top, item_line, "import",
                                "a text path", "write the path as text"))
            continue
        items.append((str(item), item_line))
    seen: set[str] = set()
    for text, item_line in sorted(items):
        rel, path_errors = _import_path_errors(text, root, folder)
        if path_errors:
            for expected, fix in path_errors:
                errors.append(Error(top, item_line,
                                    "import", expected, fix))
            continue
        if rel in seen:
            errors.append(Error(top, item_line, "import",
                                "one import of each file; the same file is listed twice",
                                "remove the repeated import"))
            continue
        seen.add(rel)
        imported.add(rel)
        path = folder / rel
        before = len(errors)
        value = _read_pattern_map(path, root, errors)
        if value is None:
            if len(errors) == before:
                errors.append(Error(_rel_raw(root, path), 1, "patterns", "at least one pattern",
                                    "add a pattern or remove the import"))
            continue
        pattern_keys = [key for key in value if str(key) != "import"]
        if "import" in value:
            errors.append(Error(_rel_raw(root, path),
                                _key_line(value, "import"), "import",
                                "patterns, not import: an imported file may not import",
                                "move the patterns here; patterns.yaml is the one table of contents"))
        if not pattern_keys:
            errors.append(Error(_rel_raw(root, path), 1, "patterns", "at least one pattern",
                                "add a pattern or remove the import"))
        for name, definition in value.items():
            if str(name) == "import":
                continue
            entries.append((str(name), definition, _rel_raw(root, path),
                            _key_line(value, name)))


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
    if rel in CONTRACT_FILES:
        return "", [(f"a pattern file other than {rel!r}",
                     f"import a file with patterns, not {rel}")]
    if rel.startswith("validators/") or rel.startswith("helpers/"):
        return "", [(f"a pattern file outside validators/ and helpers/, not {rel!r}",
                     "move the patterns out of validators/ or helpers/")]
    if _link_on_way(folder, rel):
        return "", [(f"a path with no symbolic link on the way, not {rel!r}",
                     "replace the link with a regular file or folder")]
    if not (folder / rel).is_file():
        return "", [(f"a file at .lekalo14/{rel}",
                     f"create .lekalo14/{rel} or remove the import")]
    return rel, []


def _check_entries(root: Path, folder: Path, errors: list[Error]) -> None:
    """Only the files and folders of the contract may sit in .lekalo14."""
    allowed_dirs = {"patterns", "validators", "helpers"}
    for entry in sorted(folder.iterdir(), key=lambda p: p.name):
        if entry.is_symlink():
            continue
        if entry.name == "shared" and entry.is_dir():
            errors.append(Error(_rel(root, entry), 1, "lekalo14",
                                "no .lekalo14/shared", "copy the pattern into the project"))
            continue
        if entry.is_file() and entry.name in CONTRACT_FILES:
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
        if entry.is_file() and entry.suffix == ".yaml":
            continue  # imported, or _check_unread says that nobody reads it
        errors.append(Error(_rel(root, entry), 1, "lekalo14",
                            "only the files of the contract in .lekalo14",
                            "move it out or name it as the contract says"))


def _check_pattern_entries(root: Path, folder: Path, errors: list[Error]) -> None:
    """Only .lekalo14/patterns/<topic>.yaml is read; non-yaml entries are errors."""
    for path, is_symlink in walk_lekalo14(folder):
        if is_symlink or path.is_dir():
            continue
        if path.suffix == ".yaml":
            continue
        errors.append(Error(_rel(root, path), 1, "patterns",
                            "only patterns/<topic>.yaml",
                            "move it out or name it as patterns/<topic>.yaml"))


def _check_unread(root: Path, folder: Path, errors: list[Error], read_files: set[str]) -> None:
    """A YAML file nobody reads is an error: no rule may lie there unread."""
    known = {f".lekalo14/{name}" for name in CONTRACT_FILES}
    for path, is_symlink in walk_lekalo14(folder, ".yaml"):
        if is_symlink or not path.is_file():
            continue
        rel = _rel_raw(root, path)
        if rel in known or rel in read_files:
            continue
        errors.append(Error(rel, 1, "patterns",
                            "nobody reads it; import it or remove it",
                            "import it in .lekalo14/patterns.yaml or remove the file"))

def _symlink_errors(root: Path, folder: Path) -> list[Error]:
    """Every symlink inside .lekalo14 is an error: a link can point outside the project."""
    errors: list[Error] = []
    if folder.is_symlink():
        errors.append(Error(_rel_raw(root, folder), 1, "lekalo14",
                            "no symlink in .lekalo14", "replace it with a regular file or folder"))
        return errors
    if not folder.is_dir():
        return errors
    for path, is_symlink in walk_lekalo14(folder):
        if is_symlink:
            errors.append(Error(_rel_raw(root, path), 1, "lekalo14",
                                "no symlink in .lekalo14",
                                "replace it with a regular file or folder"))
    return errors
