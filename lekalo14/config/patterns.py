"""Filter 2: pattern sources into patterns, and their validators and helpers."""
from __future__ import annotations

import re
from pathlib import Path

from ..read import Error, YMap
from ..view import Cache, internal_parts
from .base import (PLACE_FIELDS, SYSTEM_DIR, Config, Reading, _as_list,
                   _check_fields, _key_line, _kind, _line_of, _paths, _show)
from .validators import _check_code_files, _check_validators, _validator_name_error, _validator_name_ok


def step(reading: Reading) -> Reading:
    """Convert every pattern source, then check validators and helpers."""
    config, errors = _read_patterns(reading.config, reading.pattern_sources,
                                    reading.root, reading.errors, reading.origin,
                                    reading.validate, reading.cache)
    reading.config = config
    reading.errors = errors
    return reading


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
        out["todo_errors"].append(Error(file, _key_line(value, "description"), name,
                                        "the entity which this pattern describes",
                                        "write: description: One command of the app",
                                        soft=True, category="patterns"))
    return out


def _pattern_paths(name: str, value, file: str, errors: list[Error]):
    """The files and except paths of one pattern."""
    files = _paths(value, "files", file, errors)
    if "files" in value and not files and not errors:
        errors.append(Error(file, _key_line(value, "files"), name,
                            "at least one path", "write files: ..."))
    return files, _paths(value, "except", file, errors)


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
        if (parts := internal_parts(word))[0]:
            if not re.fullmatch(r"[a-z][a-z0-9_]*", parts[1]):
                errors.append(Error(file, line, name, "internal.<name>: letters a-z, digits, _",
                                    "write the name of a built-in validator"))
                continue
            available = sorted(path.stem for path in SYSTEM_DIR.joinpath("validators").glob("*.py")) \
                if SYSTEM_DIR.is_dir() else []
            if parts[1] not in available:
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
        _check_code_files(config, "helpers", root, errors, cache)
    return config, errors
