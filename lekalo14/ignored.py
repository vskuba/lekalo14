"""What the map and the analyzer do not read, for the chip Ignored of the page, and the way to change it.

Every hidden folder or file comes with its reason: a rule of `ignore` in project.yaml, a line of a git ignore
file, or a git repository of its own.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from .config import config_read
from .config.base import LOCAL
from .files import files_file_write, git_run, list_files
from .read import Error

SETTINGS = f".lekalo14/{LOCAL}"
START = """# The settings of this machine, git does not see this file.
# What stands here goes instead of the same field of project.yaml.
import: project.yaml
"""
OWN_REPOSITORY = "a git repository of its own"
# what Python writes beside every module: a row of it in each folder would hide the others
NOISE = "__pycache__"


def ignored_config(root):
    """The config as the map reads it: `ignore` of project_local.yaml goes instead of the one of project.yaml.

    Only the map and the analyzer ask for it. The check and the lock keep to project.yaml, which everybody has.
    """
    config, errors = config_read(Path(root))
    if config is not None and config.local_ignore is not None:
        config.ignore = config.local_ignore
    return config, errors


def ignored_rows(root, config) -> list:
    """[[path, reason, own]] of what is not read; a folder ends in `/`, `own` is 1 when a rule of `ignore` hides it, 0 when git does."""
    names, by_git = list_files(root)[0], _by_git(root)
    ruled = _by_rules(names, config)
    ruled |= _by_rules_empty(root, names, config, {**by_git, **ruled})
    folders = tuple(path for path in ruled if path.endswith("/"))  # what git hides inside them needs no row of its own
    by_git = {path: reason for path, reason in by_git.items() if not path.startswith(folders)}
    return sorted([path, reason, int(path in ruled)] for path, reason in {**by_git, **ruled}.items())


def ignored_local_write(root) -> bool:
    """Write project_local.yaml when there is none and hide it from git with the map; whether it was written."""
    ignored_map_hide(root)
    try:
        files_file_write(root, SETTINGS, START)
    except FileExistsError:
        return False
    return True


def ignored_map_hide(root) -> None:
    """Keep the settings and the map out of git by .lekalo14/.gitignore, its other lines stay."""
    place = ".lekalo14/.gitignore"
    path = Path(root) / place
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    lacking = [one for one in ("map.html", LOCAL, ".gitignore") if one not in text.splitlines()]
    if lacking:
        files_file_write(root, place, text + "\n" * (text != "" and not text.endswith("\n"))
                         + "\n".join(lacking) + "\n", replace=True)


def ignored_write(root, add, remove) -> list:
    """Put paths under `ignore` of project_local.yaml and take others out; the errors when it cannot be done.

    The first change takes the rules of project.yaml along, since this list goes instead of them. Only the lines
    of the named paths change, the rest of the file stays as a person wrote it.
    """
    config, errors = config_read(Path(root))
    if errors or config is None:
        return errors
    wild = next((one for one in add if re.search(r'[*{}"\\\n]', one) or one.startswith("/") or ".." in one.split("/")), None)
    if wild is not None:
        return [Error(SETTINGS, 1, "ignore", f"a plain path of the project, not {wild!r}", "write this rule by hand")]
    shared = config.ignore
    rules = shared if config.local_ignore is None else config.local_ignore
    held = {entry["files"][0].raw for entry in rules if len(entry["files"]) == 1}
    names, gone = list_files(Path(root))[0], set()
    for one in remove:
        inside = [name for name in names if name == one or one.endswith("/") and name.startswith(one)]
        hiding = {gap.raw for entry in rules for gap in entry["files"]
                  if gap.raw == _rule_of(one) or any(gap.match(name) is not None for name in inside)}
        if not hiding:
            return [Error(SETTINGS, 1, "ignore", f"a rule that hides {one!r}", "name a path that `ignore` hides")]
        gone |= hiding
    ignored_local_write(root)
    if config.local_ignore is None:
        _change_lines(root, lambda lines, _rules: _with_rules(lines, [
            ([gap.raw for gap in entry["files"]], entry["description"]) for entry in shared]))
    _change_lines(root, lambda lines, rules: _without_rules(lines, rules, gone, bool(shared)))
    _change_lines(root, lambda lines, _rules: _with_rules(lines, [
        ([_rule_of(one)], "chosen on the map") for one in dict.fromkeys(add) if _rule_of(one) not in held]))
    return []


def _change_lines(root, change):
    """Write the settings again with what `change` makes of their lines and rules."""
    lines = (Path(root) / SETTINGS).read_text(encoding="utf-8").splitlines()
    rules = config_read(Path(root))[0].local_ignore or []
    files_file_write(root, SETTINGS, "\n".join(change(list(lines), rules)) + "\n", replace=True)


def _without_rules(lines, rules, gone, keep_empty):
    """The lines without the paths of `gone`; an empty `ignore` stays only when it hides the one of project.yaml."""
    left = {entry["line"]: [gap.raw for gap in entry["files"] if gap.raw not in gone] for entry in rules}
    drop = [entry["line"] for entry in rules if len(left[entry["line"]]) < len(entry["files"])]
    for line in sorted(drop, reverse=True):
        del lines[line - 1:_entry_end(lines, line)]
    if drop and len(drop) == len(rules):
        at = _ignore_line(lines)
        lines[at:at + 1] = ["ignore: []"] if keep_empty else []
    return _with_rules(lines, [(left[entry["line"]], entry["description"]) for entry in rules
                               if entry["line"] in drop and left[entry["line"]]])


def _rule_of(path):
    """The rule that holds one path: a folder takes everything inside it."""
    return path + "**" if path.endswith("/") else path


def _entry_end(lines, line):
    """The number of the last line of the entry that begins at `line`."""
    indent = len(lines[line - 1]) - len(lines[line - 1].lstrip())
    end = line
    while end < len(lines) and lines[end].strip() and len(lines[end]) - len(lines[end].lstrip()) > indent:
        end += 1
    return end


def _ignore_line(lines):
    """The number of the line that opens `ignore`, None when there is none."""
    return next((n for n, line in enumerate(lines) if re.match(r"ignore\s*:", line)), None)


def _with_rules(lines, rules):
    """The lines with new rules, pairs of paths and a description, at the top of `ignore`."""
    if not rules:
        return lines
    at = _ignore_line(lines)
    if at is None:
        lines, at = [*lines, "ignore:"], len(lines)
    elif re.fullmatch(r"ignore\s*:\s*\[\s*\]\s*", lines[at]):
        lines[at] = "ignore:"
    entry = re.match(r"(\s*)- ", lines[at + 1]) if at + 1 < len(lines) else None
    space, text = entry[1] if entry else "  ", lambda one: json.dumps(one, ensure_ascii=False)
    new = [row for files, why in rules for row in (
        f"{space}- files: {text(files[0]) if len(files) == 1 else text(files)}", f"{space}  description: {text(why)}")]
    return lines[:at + 1] + new + lines[at + 1:]


def _by_rules(names, config):
    """{path: description} of what `ignore` hides, a folder in one row when nothing of it is read."""
    taken, alive = {}, {""}
    for name in names:
        why = next((entry["description"] for entry in config.ignore
                    if any(gap.match(name) is not None for gap in entry["files"])), None)
        if why is not None:
            taken[name] = why
            continue
        folder = _folder(name)
        while folder not in alive:
            alive.add(folder)
            folder = _folder(folder)
    hidden = {}
    for name, why in taken.items():
        place, up = name, _folder(name)
        while up not in alive:
            place, up = up, _folder(up)
        hidden.setdefault(place, " ".join(why.split()))
    return hidden


def _by_rules_empty(root, names, config, shown):
    """{folder: description} of the rules for a folder where git shows no file: they hide nothing yet, but they are written."""
    empty = {}
    for entry in config.ignore:
        for gap in entry["files"]:
            place = gap.raw.removesuffix("**")
            if place == gap.raw or not place.endswith("/") or not (Path(root) / place).is_dir():
                continue
            if any(name.startswith(place) for name in names) or any(place.startswith(one) for one in shown if one.endswith("/")):
                continue
            empty.setdefault(place, " ".join(entry["description"].split()))
    return empty


def _folder(path):
    """The folder a file or a folder lies in, with `/` at its end; nothing at the root."""
    above = path.rstrip("/").rpartition("/")[0]
    return above + "/" if above else ""


def _by_git(root):
    """{folder: reason} of the folders git hides and of the repositories inside this one."""
    top = []
    for one in sorted(_git(root, "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--directory")):
        if one.endswith("/") and NOISE not in one.split("/") and not (top and one.startswith(top[-1])):
            top.append(one)
    hidden = {}
    while top:
        # four answers for each path: the ignore file, its line, its pattern and the path
        said = _git(root, "check-ignore", "-z", "-v", "-n", "--stdin", given="\0".join(top), empty=True)
        top = []
        for source, line, pattern, path in zip(*[iter(said)] * 4):
            if pattern:
                hidden[path] = f"{pattern} in {_short(source)}:{line}"
            else:  # no line names the folder itself, everything inside it is hidden
                top += [f"{path}{one.name}/" for one in os.scandir(root / path)
                        if one.is_dir(follow_symlinks=False) and one.name != NOISE]
    for one in _git(root, "ls-files", "-z", "--stage"):
        if one.startswith("160000 "):
            hidden[one.split("\t", 1)[1] + "/"] = OWN_REPOSITORY
    for one in _git(root, "ls-files", "-z", "--others", "--exclude-standard"):
        if one.endswith("/"):
            hidden[one] = OWN_REPOSITORY
    return hidden


def _short(source):
    """The ignore file as a person names it: `~` for the home folder."""
    home = os.path.expanduser("~") + os.sep
    return "~/" + source[len(home):] if source.startswith(home) else source


def _git(root, *words, given="", empty=False):
    """The answers of git, parted by NUL; none when it is no git folder."""
    said = os.fsdecode(git_run(root, *words, input=os.fsencode(given)).stdout).split("\0")
    return said if empty else [one for one in said if one]
