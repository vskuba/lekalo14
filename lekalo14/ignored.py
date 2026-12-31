"""What the check and the analyzer do not read, for the chip Ignored of the page.

Every hidden folder or file comes with its reason: a rule of `ignore` in project.yaml, a line of a git ignore
file, or a git repository of its own.
"""
from __future__ import annotations

import os

from .files import git_run, list_files

OWN_REPOSITORY = "a git repository of its own"
# what Python writes beside every module: a row of it in each folder would hide the others
NOISE = "__pycache__"


def ignored_rows(root, config) -> list:
    """[[path, reason]] of what is not read; a folder ends in `/`."""
    hidden = {**_by_git(root), **_by_rules(list_files(root)[0], config)}
    return sorted([path, reason] for path, reason in hidden.items())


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
