"""What a person sees of a changed rule: how it was written before and how it is written after."""
from __future__ import annotations

import difflib
import re
from pathlib import Path

import yaml

from .colour import _one_line
from .view import walk_lekalo14

MOST_LINES = 60
_KEY = re.compile(r"""^("[^"]+"|'[^']+'|[^\s#:'"][^:]*):(\s|$)""")


def rules_change(before: dict[str, bytes], root: Path, details: list[str]) -> list[str]:
    """The entries of .lekalo14/*.yaml that changed or are gone, each before and after."""
    old, new = _entries(before), _entries(_present(root))
    changed = [key for key, (_rel, lines) in old.items()
               if _meaning(lines) != _meaning(new.get(key, ("", []))[1])]
    # A new entry of the debt, the exceptions or the settings weakens too; a new pattern only adds.
    changed += [key for key in new if key not in old and key[0]]
    changed.sort(key=lambda key: not any(
        re.search(rf"\bpattern {re.escape(key[1])}(?=[\s:)])", detail) for detail in details))
    shown: list[str] = []
    for number, key in enumerate(changed):
        block = _block(key, old.get(key), new.get(key))
        if shown and len(shown) + len(block) > MOST_LINES:
            left = len(changed) - number
            shown.append(f"and {left} more changed {'entry' if left == 1 else 'entries'} in .lekalo14/")
            break
        shown += block
    return shown[:-1] if shown and not shown[-1] else shown


def rule_lines(root: Path, names: list[str]) -> list[str]:
    """The patterns as they are written in .lekalo14/, each under the name of its file."""
    entries = _entries(_present(root))
    shown: list[str] = []
    for name in names:
        rel, lines = entries.get(("", name), ("", []))
        if lines and len(shown) + len(lines) <= MOST_LINES:
            shown += ["", f"The rule, {rel}:", *(f"  {line}" for line in lines)]
    return [_one_line(line) for line in shown]


def _block(key: tuple[str, str], old, new) -> list[str]:
    """One entry in two parts; '-' marks a line that is gone and '+' a line that is new."""
    before, after = (old or ("", []))[1], (new or ("", []))[1]
    marks = list(difflib.ndiff(before, after))
    first = [mark for mark in marks if mark[0] in " -"]
    second = [mark for mark in marks if mark[0] in " +"]
    where = (new or old)[0]
    return [f"BEFORE, {(old or new)[0]}:", *_cut(first or ["  (there was no such entry)"]), "",
            f"AFTER, {where}:", *_cut(second or [f"  ({key[1]} is deleted)"]), ""]


def _cut(lines: list[str]) -> list[str]:
    """A very long entry keeps its changed lines first of all."""
    if len(lines) <= MOST_LINES // 2:
        return lines
    kept = [line for line in lines if line[0] in "-+"][:MOST_LINES // 2]
    return [*kept, f"  ... {len(lines) - len(kept)} more lines"]


def _present(root: Path) -> dict[str, bytes]:
    """The YAML files of the present .lekalo14 folder."""
    folder = root / ".lekalo14"
    return {path.relative_to(root).as_posix(): path.read_bytes()
            for path, is_symlink in walk_lekalo14(folder, ".yaml")
            if not is_symlink and path.is_file()}


def _entries(files: dict[str, bytes]) -> dict[tuple[str, str], tuple[str, list[str]]]:
    """Every top entry with its file and its lines; a pattern is the same one in any file."""
    entries: dict[tuple[str, str], tuple[str, list[str]]] = {}
    known = {".lekalo14/project.yaml", ".lekalo14/project_local.yaml", ".lekalo14/exceptions.yaml", ".lekalo14/debt.yaml"}
    for rel, data in sorted(files.items()):
        if not rel.endswith(".yaml"):
            continue
        shared = rel not in known
        key = None
        for line in data.decode("utf-8-sig", "replace").splitlines():
            match = _KEY.match(line)
            if match:
                name = match.group(1).strip("\"'")
                if name == "import":
                    key = None
                    continue
                key = ("" if shared else rel, name)
                entries[key] = (rel, [])
            if key is not None and line.strip() and not line.startswith("#"):
                entries[key][1].append(line)
    return entries


def _meaning(lines: list[str]):
    """The value of an entry, so that a comment or an indent is no change of a rule."""
    try:
        return yaml.safe_load("\n".join(lines))
    except yaml.YAMLError:
        return lines
