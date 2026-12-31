"""The config pipe: one filter per file, over one Reading, in one list.

Search: config_read, read .lekalo14 folder, config pipe
"""
from __future__ import annotations

from pathlib import Path

from ..read import Error
from ..view import Cache
from . import designs, keyed, patterns, project, proof
from .bad import bad_literal, bad_rest
from .base import Config, FIELDS, Field, Reading, SYSTEM_DIR
from .proof import _prove
from .sources import _read_folder, _shadow_error, resolve_imports
from .validators import _check_code_files, _check_validators, _code_hash, validator_text

STEPS = (project.step, patterns.step, designs.step, keyed.step, proof.step)

__all__ = ["STEPS", "Config", "Error", "FIELDS", "Field", "Reading", "SYSTEM_DIR",
           "bad_literal", "bad_rest", "config_read", "resolve_imports",
           "validator_text"]


def _run_pipe(reading: Reading) -> Reading:
    """Run the filters in order, stopping at the first that sets `done`."""
    for step in STEPS:
        reading = step(reading)
        if reading.done:
            break
    return reading


def _run_folder(root: Path, folder: Path, origin: str, cache: Cache,
                validate: bool = True) -> tuple[Config | None, list[Error]]:
    """Open one folder and run every step over it."""
    reading, errors = _read_folder(root, folder, origin, validate, cache)
    if reading is None:
        return None, errors
    reading = _run_pipe(reading)
    return reading.config, reading.errors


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
        system, system_errors = _run_folder(SYSTEM_DIR.parent, SYSTEM_DIR, "system", cache,
                                            validate=False)
    if system is not None and SYSTEM_DIR.resolve() == folder_path.resolve():
        system.root, system.folder = project_root, folder_path
        system.system_only = True
        _check_validators(system, project_root, system_errors, cache, "system")
        _check_code_files(system, "helpers", project_root, system_errors, cache)
        return system, system_errors
    project, project_errors = _run_folder(project_root, folder_path, "project", cache)
    if project is None:
        return None, system_errors + project_errors
    errors = system_errors + project_errors
    if system is not None:
        for name, pattern in project.patterns.items():
            if name not in system.patterns:
                continue
            errors.append(Error(pattern["file"], pattern["line"], name,
                                f"a project pattern name different from the system pattern {name!r}",
                                "rename the project pattern"))
        config = _merge_configs(system, project, project_root, folder_path)
        return config, errors
    project.pattern_list = list(project.patterns.values())
    return project, errors


def _merge_configs(system: Config, project: Config, root: Path, folder: Path) -> Config:
    """One ordered list: every system pattern first, then every project pattern."""
    config = Config(root=root, folder=folder, format=project.format,
                    profile=project.profile, timeout=project.timeout,
                    ignore=project.ignore, local_ignore=project.local_ignore, exceptions=project.exceptions,
                    debt=project.debt,
                    todo_errors=system.todo_errors + project.todo_errors,
                    code_hashes=project.code_hashes, designs=project.designs)
    config.pattern_list = list(system.patterns.values()) + list(project.patterns.values())
    for pattern in config.pattern_list:
        config.patterns[pattern["name"]] = pattern
    return config
