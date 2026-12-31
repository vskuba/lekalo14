"""The map of a project as one HTML page: read only, from the same reader as the check.

The drawing lives in page.html beside this file and gets everything from one JSON block.
The page asks nothing from the network.
"""
from __future__ import annotations

import ast
import json
import os
import re
import shlex
import sys
from pathlib import Path

from .config import SYSTEM_DIR, bad_literal
from .design import _by_copy, _copies
from .kinds import CUSTOM, PURPOSE, kind_title
from .files import files_file_write
from .gaps import gaps_bind
from .ignored import ignored_map_hide, ignored_rows
from .modules import helper_users
from .report import check_outcome
from .scanner import CannotTakeApart
from .view import Cache, ViewError, cache_places, code_files

PAGE = ".lekalo14/map.html"
LINE_MAX = 110
BAD_MAX = 1500


def page_write(root, config, infos) -> Path:
    """Write the page beside the patterns, over the former one, and keep it out of git."""
    data = json.dumps(_page_data(root, config, infos), ensure_ascii=False, separators=(",", ":"))
    template = (Path(__file__).parent / "page.html").read_text(encoding="utf-8")
    before, after = template.split("__DATA__")
    before = before.replace("__TITLE__", root.name.replace("&", "&amp;").replace("<", "&lt;"))
    ignored_map_hide(root)
    files_file_write(root, PAGE, before + data.replace("<", "\\u003c") + after, replace=True)
    return root / PAGE


def page_reason(root, reason: str) -> None:
    """Say on the page why the installed analyzer did not read the project."""
    text = json.dumps(reason, ensure_ascii=False).replace("<", "\\u003c")
    page = (root / PAGE).read_text(encoding="utf-8")
    files_file_write(root, PAGE, page.replace('const REASON = "";', f"const REASON = {text};", 1), replace=True)


def page_command(root):
    """The command that writes this map again from any folder: into the project, then its own lekalo14.

    A lekalo14 that lives inside the project is named from there, the home folder is `~`.
    """
    root = Path(os.path.abspath(root))
    program = Path(sys.executable).with_name("lekalo14")
    if program.is_relative_to(root):
        program = shlex.quote(str(program.relative_to(root)))
    elif program.exists():
        program = _shell_path(program)
    else:
        program = "lekalo14"
    return f"cd {_shell_path(root)} && {program} map --html"


def _shell_path(path):
    """The path for a terminal, `~` for the home folder and quotes only where they are needed."""
    home = Path.home()
    if path != home and path.is_relative_to(home):
        return "~/" + shlex.quote(str(path.relative_to(home)))
    return shlex.quote(str(path))


def _one_line(text):
    """The text on one line."""
    return " ".join(str(text).split())


def _folder_of(root):
    """The repository folder for the header: from home when it lies there."""
    folder = os.path.abspath(root)
    home = os.path.expanduser("~")
    return "~" + folder[len(home):] if folder.startswith(home + os.sep) else folder


def _page_data(root, config, infos):
    """Everything the drawing needs, as plain lists and mappings."""
    patterns = [_pattern_data(root, one) for one in config.pattern_list]
    place = {one["name"]: at for at, one in enumerate(patterns)}
    cache = Cache()
    files = [_file_data(root, info, config, place, cache) for info in infos]
    return {
        "project": root.name,
        "folder": _folder_of(root),
        "patterns": patterns,
        "designs": [_design_data(root, one, config, infos) for one in config.designs.values()],
        **_functions_data(root, config),
        "exceptions": _keyed_data(config.exceptions),
        "debt": _keyed_data(config.debt),
        "errors": _errors_data(root, config, infos),
        "files": files,
        "ignored": ignored_rows(root, config),
        "ignored_file": "project.yaml" if config.local_ignore is None else "project_local.yaml",
        "command": page_command(root),
    }


def _pattern_data(root, pattern):
    """One pattern as it is written, with its place in the YAML."""
    base = SYSTEM_DIR.parent if pattern["builtin"] else root
    return {
        "name": pattern["name"],
        "description": _one_line(pattern["description"]),
        "system": pattern["builtin"],
        "source": pattern["file"],
        "line": pattern["line"],
        "yaml": _yaml_block(base / pattern["file"], pattern["line"]),
        "files": [gap.raw for gap in pattern["files"]],
        "except": [gap.raw for gap in pattern["except"]],
        "lines": [{"place": one["place"], "never": one["never"], "raw": one["gap"].raw}
                  for one in pattern["requirements"]],
        "validators": [{"name": one["name"], "settings": one["settings"]}
                       for one in pattern["validators"]],
    }


def _yaml_block(path, line):
    """The lines of one top key of a YAML file, up to the next one."""
    rows = path.read_text(encoding="utf-8").splitlines()[line - 1:]
    end = next((at for at, row in enumerate(rows) if at and row and not row[0].isspace()), len(rows))
    return "\n".join(rows[:end]).rstrip()


def _file_data(root, info, config, place, cache):
    """One file: its path, its length and every pattern that judges it."""
    judged = []
    for name, captures in info.matches:
        pattern = config.patterns[name]
        glob = next(at for at, gap in enumerate(pattern["files"]) if gap.match(info.path) is not None)
        judged.append([place[name], glob, captures,
                       _fitted_lines(root, info, pattern, captures, cache)])
    # lekalo14 reads a file only when a pattern looks inside; the length is wanted for every file
    text, path = info.text, root / info.path
    if text is None:
        text = path.read_bytes().decode("utf-8", "replace") if path.is_file() else ""
    return {"path": info.path, "length": len(text.splitlines()), "judged": judged,
            "cut": _cut_out(info.path, config, place)}


def _cut_out(path, config, place):
    """The patterns whose own paths take the file and whose `except` lets it go."""
    out = []
    for pattern in config.pattern_list:
        if pattern["builtin"] or not pattern["except"]:
            continue
        by = next((gap.raw for gap in pattern["except"] if gap.match(path) is not None), None)
        if by is not None and any(gap.match(path) is not None for gap in pattern["files"]):
            out.append([place[pattern["name"]], by])
    return out


def _fitted_lines(root, info, pattern, captures, cache):
    """For every required line the first real line that fits it: number and text, or 0."""
    found = []
    for one in pattern["requirements"]:
        if one["never"]:
            continue
        gap = gaps_bind(one["gap"], tuple(sorted(captures.items())))
        try:
            text = info.text if one["place"] == "anywhere" else \
                getattr(cache_places(cache, root, info.path), one["place"])
        except (CannotTakeApart, ViewError):  # such a file fits nothing
            text = None
        hits = gap.lines(text or "")
        if not hits:
            found.append(0)
            continue
        number = hits[0][0]
        row = text.splitlines()[number - 1].strip()
        found.append([number, row if len(row) <= LINE_MAX else row[:LINE_MAX] + "…"])
    return found


def _design_data(root, design, config, infos):
    """One design pattern: its roles, the names its copies share and the copies themselves."""
    designs = config.designs
    files = {}
    for info in infos:
        for name, captures in info.matches:
            files.setdefault(name, []).append((info.path, captures))
    found = {name: _by_copy(name, design.key, files, designs)
             for role in design.roles for name in role.names}

    def shown(name, one):
        return " · ".join(ast.literal_eval(one)) if name in designs else one

    copies = []
    for values in sorted(_copies(design, files, designs)):
        copies.append({"values": dict(zip(design.key, values)),
                       "roles": [{name: [shown(name, one) for one in found[name].get(values, [])]
                                  for name in role.names} for role in design.roles]})
    return {
        "name": design.name,
        "description": _one_line(design.description),
        "kind": kind_title(design.kind) if design.kind in PURPOSE else "",
        "purpose": "" if design.kind == CUSTOM else PURPOSE.get(design.kind, ""),
        "source": design.file,
        "line": design.line,
        "yaml": _yaml_block(root / design.file, design.line),
        "key": list(design.key),
        "roles": [{"names": list(role.names), "mark": role.mark, "title": role.title} for role in design.roles],
        "copies": copies,
    }


def _errors_data(root, config, infos):
    """What the check itself finds, as rows: kind, file, line, whose, what."""
    rows, judges = [], {info.path: [name for name, _captures in info.matches] for info in infos}
    for error in check_outcome(root).errors:
        if error.group:
            kind = "missing" if error.name.startswith("needs ") else "extra"
            what = " or ".join(path for path, _words in error.group[2][1:])
            rows.append([kind, error.file, error.line, error.group[0],
                         error.group[2][0][1] + (f"; or {what}" if what else "")])
        elif error.category == "files":
            rows.append(["none", error.file, error.line, "", ""])
        elif error.line_rule:
            # the check names the pattern only when a file has several
            line, named, whose = error.name.rpartition(" (pattern ")
            if not named:
                line, whose = error.name, next(
                    (f"{name})" for name in judges.get(error.file, ())
                     if any(one["gap"].raw == error.name for one in config.patterns[name]["requirements"])), ")")
            rows.append(["line", error.file, error.line, whose[:-1], f"{line}\n{error.fix}"])
        else:
            rows.append(["other", error.file, error.line, "", str(error).partition("  ")[2]])
    return rows


def _functions_data(root, config):
    """The validators of the project, the built-in ones a pattern names, and the helpers."""
    folder = root / ".lekalo14" / "validators"
    paths = {path.relative_to(folder).with_suffix("").as_posix(): path for path in code_files(folder)}
    for pattern in config.pattern_list:
        for ask in pattern["validators"]:
            if ask["name"].startswith("internal."):
                paths[ask["name"]] = SYSTEM_DIR / "validators" / f"{ask['name'][9:]}.py"
    own = sorted(name for name in paths if not name.startswith("internal."))
    helpers = {path.relative_to(root / ".lekalo14/helpers").with_suffix("").as_posix(): path
               for path in code_files(root / ".lekalo14" / "helpers")}
    users = {name: helper_users(root, name, own) for name in helpers}
    says = {name: _first_paragraph(ast.get_docstring(ast.parse(path.read_text(encoding="utf-8"))) or "")
            for name, path in helpers.items()}
    out = []
    for name, path in sorted(paths.items()):
        text = path.read_text(encoding="utf-8")
        samples = bad_literal(text)[0] or []
        out.append({
            "name": name,
            "system": name.startswith("internal."),
            "source": f".lekalo14/validators/{name.removeprefix('internal.')}.py",
            "about": _first_paragraph(ast.get_docstring(ast.parse(text)) or ""),
            "helpers": [one for one in sorted(helpers) if name in users[one]],
            "bad": [{"settings": settings, "files": [[path, _cut(sample)] for path, sample in pairs]}
                    for settings, pairs in samples],
        })
    return {"validators": out, "helpers": [
        {"name": name, "source": f".lekalo14/helpers/{name}.py", "about": says[name], "users": users[name]}
        for name in sorted(helpers)]}


def _first_paragraph(text):
    """The first paragraph of a docstring on one line."""
    return _one_line(re.split(r"\n\s*\n", text.strip())[0])


def _cut(text):
    """A bad sample, not longer than the page can use."""
    return text if len(text) <= BAD_MAX else f"{text[:BAD_MAX]}\n… {len(text):,} characters in all"


def _keyed_data(value):
    """Exceptions or debt as rows: file, name of the error, reason."""
    return [[path, name, _one_line(text)] for path, rows in value.items()
            for name, (text, _line) in rows.items()]
