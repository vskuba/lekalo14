"""Add except paths when a pattern path also fits files of another pattern."""
from __future__ import annotations

from ..gaps import GapError, gaps_path
from .base import Draft, _builtin


def step(draft: Draft) -> Draft:
    """Add except paths for the files another pattern owns but this path also fits."""
    _conflicts(draft.patterns, draft.all_paths)
    return draft


def _conflicts(patterns, all_paths):
    """Add except paths when a pattern path also fits files of another pattern."""
    for pattern in patterns:
        if pattern["path"] is None:
            continue
        own = set(pattern["files"])
        conflicts = [path for path in all_paths if path not in own
                     and (not _builtin(path) or (pattern["lines"] and
                          path.rsplit("/", 1)[-1] in {"__init__.py", "conftest.py"}))
                     and any(gaps_path(p).match(path) is not None
                             for p in (pattern.get("paths") or [pattern["path"]]))]
        excepts = []
        for other in patterns:
            if other is pattern or other["path"] is None:
                continue
            hits = set(conflicts) & set(other["files"])
            if not hits or hits != set(other["files"]):
                continue
            if any(gaps_path(other["path"]).match(path) is not None for path in own):
                continue
            short = _short_except(pattern["path"], other["path"], pattern["files"], hits)
            if short not in excepts:
                excepts.append(short)
            conflicts = [path for path in conflicts if path not in hits]
        for path in sorted(conflicts):
            if path in excepts:
                continue
            if path.rsplit("/", 1)[-1] in {"__init__.py", "conftest.py"} \
                    or any(path in other["files"] for other in patterns if other is not pattern):
                excepts.append(path)
        pattern["except"] = excepts


def _short_except(own_path: str, other_path: str, own_files, hits) -> str:
    """A short except for a partner path differing by a fixed `_test` or `test_` mark."""
    own_parts, other_parts = own_path.split("/"), other_path.split("/")
    if len(own_parts) != len(other_parts):
        return other_path
    folders = []
    for own_folder, other_folder in zip(own_parts[:-1], other_parts[:-1]):
        if "{" in own_folder or "{" in other_folder or "*" in own_folder or "*" in other_folder:
            folders.append("*")
        elif own_folder == other_folder:
            folders.append(own_folder)
        else:
            return other_path
    own_name, other_name = own_parts[-1], other_parts[-1]
    own_stem, dot, own_ext = own_name.rpartition(".")
    other_stem, dot2, other_ext = other_name.rpartition(".")
    if not dot or not dot2 or own_ext != other_ext:
        return other_path
    if other_stem.startswith(own_stem) and len(other_stem) > len(own_stem) \
            and not any(ch in "{}*" for ch in other_stem[len(own_stem):]):
        stem = "*" + other_stem[len(own_stem):]
    elif other_stem.endswith(own_stem) and len(other_stem) > len(own_stem) \
            and not any(ch in "{}*" for ch in other_stem[:-len(own_stem)]):
        stem = other_stem[:-len(own_stem)] + "*"
    else:
        return other_path
    candidate = "/".join(folders + [stem + "." + own_ext])
    try:
        matcher = gaps_path(candidate)
    except GapError:
        return other_path
    if all(matcher.match(path) is not None for path in hits) \
            and not any(matcher.match(path) is not None for path in own_files):
        return candidate
    return other_path
