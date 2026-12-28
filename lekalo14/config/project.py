"""Filter 1: project.yaml into the config, or stop the pipe."""
from __future__ import annotations

from pathlib import Path

from ..read import Error, YMap
from .base import (NEWEST_FORMAT, Config, Reading, _as_list, _check_fields,
                   _key_line, _kind, _line_of, _paths, _rel)


def step(reading: Reading) -> Reading:
    """Read project.yaml; any project error stops the pipe with no config."""
    if "project.yaml" not in reading.raw:
        return reading
    config, project_errors = _read_project(reading.config, reading.raw["project.yaml"], reading.root)
    reading.config = config
    reading.errors = reading.errors + project_errors
    if project_errors:
        reading.config = None
        reading.done = True
    return reading


def _read_project(config: Config, value, root: Path):
    file = _rel(root, config.folder / "project.yaml")
    errors: list[Error] = []
    if not isinstance(value, YMap):
        return config, [Error(file, 1, "project", "a mapping", "write fields under project.yaml")]
    _check_fields(value, "project", file, errors)
    fmt = _kind(value.get("format"), "int", file,
                _key_line(value, "format"), errors)
    if isinstance(fmt, int):
        config.format = fmt
        if fmt < 1:
            errors.append(Error(file, _key_line(value, "format"), "format",
                                "format 1 or newer", "write format: 1"))
        elif fmt > NEWEST_FORMAT:
            errors.append(Error(file, _key_line(value, "format"), "format",
                                f"a package that knows format {fmt}",
                                f"update the package: it knows format {NEWEST_FORMAT}"))
    if "profile" in value:
        got = _kind(value.get("profile"), "profile", file,
                    _key_line(value, "profile"), errors)
        if got is not None:
            config.profile = got
    if "timeout" in value:
        got = _kind(value.get("timeout"), "int", file,
                    _key_line(value, "timeout"), errors)
        if got is not None and got > 0:
            config.timeout = got
        elif got is not None:
            errors.append(Error(file, _key_line(value, "timeout"), "timeout",
                                "a positive whole number of seconds", "write timeout: 60"))
    if "ignore" in value:
        for entry in _as_list(value["ignore"]):
            if not isinstance(entry, YMap):
                errors.append(Error(file, _line_of(entry), "ignore",
                                    "a mapping with files and description",
                                    "write one mapping per ignore"))
                continue
            _check_fields(entry, "ignore", file, errors)
            description = entry.get("description")
            config.ignore.append({"files": _paths(entry, "files", file, errors),
                                  "description": str(description) if description is not None else "",
                                  "line": entry.line})
    return config, errors
