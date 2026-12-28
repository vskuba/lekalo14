"""The config pipe: one filter per file, over one Reading, in one list.

Search: config_read, read .lekalo14 folder, config pipe
"""
from __future__ import annotations

from pathlib import Path

from ..read import Error
from ..view import Cache
from . import designs, keyed, patterns, project, proof
from .bad import _bad_from_tree, _bad_node, _literal_value, bad_literal, bad_rest
from .base import (BAD_EMPTY, BAD_LITERAL, BAD_PATHS, CONTRACT_FILES, NEWEST_FORMAT,
                   OLD_GONE, PLACE_FIELDS, REMOVED_FILES, Config, FIELDS, Field,
                   Reading, SYSTEM_DIR, _as_list, _check_fields, _key_line, _kind,
                   _line_of, _link_on_way, _old_field, _one_letter, _paths,
                   _place_lines, _rel, _rel_raw, _show, _suggest)
from .keyed import _read_keyed
from .patterns import (_convert_pattern, _pattern_paths, _pattern_places,
                       _read_patterns, _setting_values, _validator_asks)
from .project import _read_project
from .proof import _prove, _step2
from .sources import (_check_entries, _check_pattern_entries, _check_unread,
                      _import_path_errors, _pattern_entries, _read_folder,
                      _read_import_list, _read_pattern_map, _read_pattern_yaml,
                      _read_sources, _shadow_error, _symlink_errors, resolve_imports)
from .validators import (_check_code_file, _check_code_files, _check_settings,
                         _check_validators, _code_hash, _files_gap_names,
                         _function_params, _nested_code, _validator_name_error,
                         _validator_name_ok, validator_text)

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
        system, system_errors = _read_folder(SYSTEM_DIR.parent, SYSTEM_DIR, "system",
                                             validate=False, cache=cache)
    if system is not None and SYSTEM_DIR.resolve() == folder_path.resolve():
        system.root, system.folder = project_root, folder_path
        system.system_only = True
        _check_validators(system, project_root, system_errors, cache, "system")
        _check_code_files(system, "helpers", project_root, system_errors, cache)
        return system, system_errors
    project, project_errors = _read_folder(project_root, folder_path, "project", cache=cache)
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
                    ignore=project.ignore, exceptions=project.exceptions,
                    debt=project.debt,
                    todo_errors=system.todo_errors + project.todo_errors,
                    code_hashes=project.code_hashes, designs=project.designs)
    config.pattern_list = list(system.patterns.values()) + list(project.patterns.values())
    for pattern in config.pattern_list:
        config.patterns[pattern["name"]] = pattern
    return config
