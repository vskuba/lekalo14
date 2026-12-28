"""Filter 4: exceptions.yaml and debt.yaml, one file per key."""
from __future__ import annotations

from pathlib import Path

from ..read import Error, YMap
from .base import Config, Reading, _key_line, _line_of, _rel


def step(reading: Reading) -> Reading:
    """Read exceptions.yaml, then debt.yaml, when each is present."""
    if "exceptions.yaml" in reading.raw:
        config, errors = _read_keyed(reading.config, "exceptions",
                                     reading.raw["exceptions.yaml"], reading.root, reading.errors)
        reading.config = config
        reading.errors = errors
    if "debt.yaml" in reading.raw:
        config, errors = _read_keyed(reading.config, "debt",
                                     reading.raw["debt.yaml"], reading.root, reading.errors)
        reading.config = config
        reading.errors = errors
    return reading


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
            line = _key_line(file_errors, str(error_name))
            if isinstance(item, str) and item.strip():
                bucket[str(error_name)] = (str(item), line)
            else:
                expected, fix = (("a reason", "write why the error is allowed") if kind == "exceptions"
                                 else ("what is wrong", "write the target or the line"))
                errors.append(Error(file, line, str(path), expected, fix))
        target[str(path)] = bucket
    return config, errors
