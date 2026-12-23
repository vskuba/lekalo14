"""Read file texts and infer the lines a pattern requires.

Search: infer required lines, draft pattern lines
Documentation: lekalo14_propose
"""
from __future__ import annotations

import ast
import fnmatch
import re
from pathlib import Path

from .gaps import GapError, gaps_line, gaps_path
from .propose_groups import _clean_name, _key, propose_groups


def propose_lines(root, files):
    """Required lines: labels and the few beginnings, when they stand in 9 of 10 files.

    Search: infer required lines, draft pattern lines
    """
    root = Path(root)
    texts = {path: _read(root / path) for path in files}
    texts = {path: text for path, text in texts.items() if text is not None}
    files = sorted(texts)
    if len(files) < 3:
        return []
    sources = {path: _sources(texts[path], path) for path in files}
    candidates = {"# * — *", "# *", "> *", "def test_*(*"}
    for path in files:
        for line in sources[path]["doc"].splitlines():
            if ": " in line:
                candidate = line.split(": ", 1)[0] + ": *"
                try:
                    gaps_line(candidate)
                except GapError:
                    continue
                candidates.add(candidate)
    found = []
    for candidate in candidates:
        count = sum(_stands_source(sources[path], candidate) for path in files)
        if count * 10 < len(files) * 9:
            continue
        py = Path(files[0]).suffix == ".py"
        field = "code" if candidate == "def test_*(*" else ("comment" if py else "text")
        found.append({"line": candidate, "count": count, "field": field})
    found = [item for item in found if not any(
        other is not item and other["count"] == item["count"]
        and other["line"].startswith(item["line"]) for other in found)]
    found.sort(key=lambda item: (-item["count"], item["line"]))
    return found[:4]


def propose_model(root, paths, all_paths=None):
    """The patterns with their required lines.

    Search: infer required lines, draft pattern lines
    """
    root = Path(root)
    paths = sorted(paths)
    all_paths = sorted(all_paths) if all_paths is not None else list(paths)
    patterns, taken = [], set()
    for generated in _generated_patterns(paths):
        patterns.append(generated)
        taken.update(generated["files"])
    for group in propose_groups([path for path in paths if path not in taken]):
        files = sorted(group["files"])
        taken.update(files)
        lines = propose_lines(root, files)
        patterns.append({"name": group["name"], "path": group["path"],
                         "paths": [group["path"]], "files": files,
                         "lines": lines, "except": [],
                         "total": group.get("total", len(files))})
    rest = [path for path in paths if path not in taken]
    if rest:
        patterns.append({"name": "other", "path": None, "paths": [], "files": rest,
                         "lines": [], "except": [], "total": len(rest)})
    seen: set[str] = set()
    for pattern in patterns:
        base, count = pattern["name"], 2
        while pattern["name"] in seen:
            pattern["name"] = f"{base}_{count}"
            count += 1
        seen.add(pattern["name"])
    patterns = _merge_free_prefix(_merge_depth(patterns))
    _conflicts(patterns, all_paths)
    return patterns


def _is_generated(path: str) -> bool:
    """A name made by a tool: hex digits, a date, or a number only."""
    stem = Path(path).stem
    if stem.isdigit():
        return True
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}([._-].*)?", stem):
        return True
    return bool(re.fullmatch(r"[0-9a-fA-F]{12,}", stem)) and any(ch.isdigit() for ch in stem)


def _generated_patterns(paths: list[str]) -> list[dict]:
    """A pattern with a gap for each folder holding only generated names."""
    by_folder: dict[tuple[str, str], list[str]] = {}
    for path in paths:
        if _is_generated(path):
            by_folder.setdefault((str(Path(path).parent), Path(path).suffix), []).append(path)
    patterns = []
    for (parent, suffix), files in sorted(by_folder.items()):
        if any(not _is_generated(path) for path in paths
               if str(Path(path).parent) == parent):
            continue
        raw = f"{parent}/{{name}}{suffix}" if parent != "." else f"{{name}}{suffix}"
        patterns.append({"name": _clean_name(parent.rsplit("/", 1)[-1]) or "generated",
                         "path": raw, "paths": [raw], "files": sorted(files),
                         "lines": [], "except": [], "total": len(files)})
    return patterns


def _merge_depth(patterns):
    """Join groups under one folder that differ by one gap level and agree on lines."""
    out = []
    for pattern in patterns:
        if pattern["path"] is None:
            out.append(pattern)
            continue
        for kept in out:
            if kept["path"] is not None and _depth_family(kept, pattern):
                kept["paths"] = sorted(set(kept["paths"] + pattern["paths"]))
                kept["files"] = sorted(set(kept["files"] + pattern["files"]))
                kept["total"] = kept.get("total", len(kept["files"])) + \
                    pattern.get("total", len(pattern["files"]))
                if len(kept["path"].split("/")) > len(pattern["path"].split("/")):
                    kept["path"], kept["name"] = pattern["path"], pattern["name"]
                break
        else:
            out.append(pattern)
    return out


def _merge_free_prefix(patterns):
    """Join patterns with no lines that share a fixed parent of three segments or more."""
    out = list(patterns)
    changed = True
    while changed:
        changed = False
        for index, first in enumerate(out):
            if first["path"] is None or first["lines"]:
                continue
            for second in out[index + 1:]:
                if second["path"] is None or second["lines"]:
                    continue
                prefix = []
                for one, two in zip(first["path"].split("/"), second["path"].split("/")):
                    if one == two and "{" not in one and "*" not in one:
                        prefix.append(one)
                    else:
                        break
                if len(prefix) < 3:
                    continue
                first["path"] = "/".join(prefix) + "/**"
                first["paths"] = [first["path"]]
                first["files"] = sorted(set(first["files"] + second["files"]))
                first["except"] = sorted(set(first.get("except", [])) |
                                         set(second.get("except", [])))
                first["total"] = first.get("total", len(first["files"])) + \
                    second.get("total", len(second["files"]))
                for other in out:
                    if other["path"] is None:
                        other["files"] = [path for path in other["files"]
                                          if path not in first["files"]]
                        other["total"] = len(other["files"])
                out.remove(second)
                changed = True
                break
            if changed:
                break
    return out


def _depth_family(first, second):
    """Whether one path only adds one folder under the common fixed parent folder."""
    if Path(first["files"][0]).suffix != Path(second["files"][0]).suffix:
        return False
    if _key(first["files"][0])[3] != _key(second["files"][0])[3]:
        return False
    first_lines = sorted((item["line"], item["field"]) for item in first["lines"])
    second_lines = sorted((item["line"], item["field"]) for item in second["lines"])
    if first_lines != second_lines:
        return False
    return any(_paths_are_depth(one, two) for one in first["paths"] for two in second["paths"])


def _paths_are_depth(first, second):
    """One path is the other plus one folder under a common fixed parent."""
    one, two = first.split("/")[:-1], second.split("/")[:-1]
    common = 0
    while common < min(len(one), len(two)) and one[common] == two[common] and not (
            "{" in one[common] or "*" in one[common]):
        common += 1
    if common == 0:
        return False
    one, two = one[common:], two[common:]
    if len(one) > len(two):
        one, two = two, one
    return len(two) == len(one) + 1 and two[:len(one)] == one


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


def _builtin(path):
    """Whether a path is a file of a built-in pattern, at the place its pattern names."""
    name = path.rsplit("/", 1)[-1]
    if path.startswith(".lekalo14/") or name in {"__init__.py", "test_lekalo14.py", "conftest.py"}:
        return True
    if "/" in path:
        return False
    return name in {"README.md", "LICENSE", ".gitignore", "pyproject.toml", "pytest.ini"} \
        or fnmatch.fnmatch(name, "requirements*.txt")


def _read(path):
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _sources(text, path):
    """The docstring text and the code text a line candidate may stand in."""
    code = "\n".join(line.strip() for line in text.splitlines()[:40])
    if Path(path).suffix != ".py":
        return {"doc": code, "code": code}
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return {"doc": "", "code": code}
    found = ast.get_docstring(tree, clean=False) or ""
    return {"doc": "\n".join(line.strip() for line in found.splitlines()[:40]), "code": code}


def _stands_source(source, candidate):
    """Whether a candidate stands in the given source text."""
    where = "code" if candidate == "def test_*(*" else "doc"
    try:
        return bool(gaps_line(candidate).lines(source[where]))
    except GapError:
        return False
