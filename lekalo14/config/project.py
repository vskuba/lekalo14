"""Filter 1: project.yaml, then project_local.yaml over it, into the config, or stop the pipe."""
from __future__ import annotations

from pathlib import Path

from ..read import Error, YMap
from .base import (LOCAL, NEWEST_FORMAT, Config, Reading, _as_list, _check_fields,
                   _key_line, _kind, _line_of, _paths, _rel)


def step(reading: Reading) -> Reading:
    """Read project.yaml and what this machine changes in it; any project error stops the pipe with no config."""
    if "project.yaml" not in reading.raw:
        return reading
    config, project_errors = _read_project(reading.config, reading.raw["project.yaml"], reading.root)
    if LOCAL in reading.raw:
        project_errors += _read_local(config, reading.raw[LOCAL], reading.root)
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
    _read_timeout(config, value, file, errors)
    config.ignore = _read_ignore(value, file, errors)
    return config, errors


def _read_local(config: Config, value, root: Path) -> list[Error]:
    """project_local.yaml over project.yaml: what stands in it goes instead of the same field there."""
    file = _rel(root, config.folder / LOCAL)
    errors: list[Error] = []
    if not isinstance(value, YMap):
        return [Error(file, 1, "project_local", "a mapping", "write import: project.yaml")]
    _check_fields(value, "project_local", file, errors)
    if value.get("import", "project.yaml") != "project.yaml":
        errors.append(Error(file, _key_line(value, "import"), "import",
                            "project.yaml, the settings it changes", "write import: project.yaml"))
    _read_timeout(config, value, file, errors)
    if "ignore" in value:
        config.local_ignore = _read_ignore(value, file, errors)
    return errors


def _read_timeout(config: Config, value: YMap, file: str, errors: list[Error]) -> None:
    """How long one validator may run."""
    if "timeout" not in value:
        return
    got = _kind(value.get("timeout"), "int", file, _key_line(value, "timeout"), errors)
    if got is not None and got > 0:
        config.timeout = got
    elif got is not None:
        errors.append(Error(file, _key_line(value, "timeout"), "timeout",
                            "a positive whole number of seconds", "write timeout: 60"))


def _read_ignore(value: YMap, file: str, errors: list[Error]) -> list[dict]:
    """The rules of `ignore` with their lines."""
    rules: list[dict] = []
    for entry in _as_list(value["ignore"]) if "ignore" in value else []:
        if not isinstance(entry, YMap):
            errors.append(Error(file, _line_of(entry), "ignore",
                                "a mapping with files and description",
                                "write one mapping per ignore"))
            continue
        _check_fields(entry, "ignore", file, errors)
        description = entry.get("description")
        rules.append({"files": _paths(entry, "files", file, errors),
                      "description": str(description) if description is not None else "",
                      "line": entry.line})
    return rules
