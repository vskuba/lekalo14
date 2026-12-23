"""Read the .lekalo14 folder: safe YAML, every value text, steps 1 and 2 of the order."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .gaps import GapError, gaps_line, gaps_path
from .read import Fault, Text, YMap, YList, read_yaml


@dataclass
class Field:
    """One allowed field: kind converts text, `many` lets one value stand for a list."""

    name: str
    kind: str
    required: bool = False
    many: bool = False
    nested: str | None = None


@dataclass
class Config:
    """The .lekalo14 folder, read and lifted to the newest format."""

    root: Path
    folder: Path
    format: int = 1
    patterns: dict[str, dict] = field(default_factory=dict)
    links: list[dict] = field(default_factory=list)
    ignore: list[dict] = field(default_factory=list)
    exceptions: dict[str, dict[str, tuple]] = field(default_factory=dict)
    debt: dict[str, dict[str, tuple]] = field(default_factory=dict)
    allowed: dict[str, dict[str, tuple]] = field(default_factory=dict)
    read_fingerprints: dict[str, str] = field(default_factory=dict)
    todo_faults: list[Fault] = field(default_factory=list)
    errors: list[Fault] = field(default_factory=list)


FIELDS: dict[str, tuple[Field, ...]] = {
    "project": (
        Field("format", "int", required=True),
        Field("ignore", "ignore", many=True),
    ),
    "ignore": (
        Field("files", "path", required=True, many=True),
        Field("why", "text", required=True),
    ),
    "pattern": (
        Field("type", "text", required=True),
        Field("why", "text", required=True),
        Field("files", "path", required=True, many=True),
        Field("except", "path", many=True),
        Field("text", "line", many=True),
        Field("docstring", "line", many=True),
        Field("code", "line", many=True),
        Field("never", "zones"),
        Field("advice", "zones"),
        Field("empty", "bool"),
        Field("check", "text"),
        Field("test", "typefield"),
        Field("doc", "typefield"),
        Field("tests", "typefield"),
        Field("read_by", "typefield"),
        Field("uses", "names", many=True),
    ),
    "zones": (
        Field("text", "line", many=True),
        Field("docstring", "line", many=True),
        Field("code", "line", many=True),
    ),
    "link": (
        Field("path", "path", required=True),
        Field("line", "line"),
        Field("why", "text"),
    ),
    "exceptions": (),
    "debt": (),
}
ZONE_FIELDS = ("text", "docstring", "code")
TYPES: dict[str, tuple[str, ...]] = {
    "code": ("test", "doc", "uses"),
    "test": ("tests",),
    "page": (),
    "config": ("read_by",),
    "data": ("read_by",),
    "free": (),
}
TYPE_FIELDS = ("test", "doc", "tests", "read_by")
FIXED_BUILTINS = ("lekalo", "lekalo_test", "page")
NEWEST_FORMAT = 1
LIFT: dict[int, object] = {}


def config_read(folder: Path) -> tuple[Config | None, list[Fault]]:
    """Read one .lekalo14 folder; steps 1 and 2 only, the rest of the code reads no YAML."""
    root = Path(folder)
    if (root / "project.yaml").is_file():
        folder_path, project_root = root, root.parent
    elif (root / ".lekalo14" / "project.yaml").is_file():
        folder_path, project_root = root / ".lekalo14", root
    else:
        fault = Fault(str(folder), 1, "project", "a .lekalo14/project.yaml file",
                      "run lekalo14 init or add the folder")
        return None, [fault]
    return _read_folder(project_root, folder_path)


def _read_folder(root: Path, folder: Path) -> tuple[Config | None, list[Fault]]:
    errors: list[Fault] = []
    raw: dict[str, object] = {}
    for name in ("project.yaml", "links.yaml", "exceptions.yaml", "debt.yaml", "allowed.yaml", "read.yaml"):
        path = folder / name
        if path.is_file():
            value, file_errors = read_yaml(path)
            errors.extend(file_errors)
            if value is not None:
                raw[name] = value
    pattern_sources: list[tuple[str, object]] = []
    if (folder / "patterns.yaml").is_file():
        value, file_errors = read_yaml(folder / "patterns.yaml")
        errors.extend(file_errors)
        if value is not None:
            pattern_sources.append(("patterns.yaml", value))
    patterns_dir = folder / "patterns"
    if patterns_dir.is_dir():
        if (folder / "patterns.yaml").exists():
            errors.append(Fault(_rel(root, patterns_dir), 1, "patterns",
                                "one of patterns.yaml or patterns/", "keep one form, not both"))
        for path in sorted(patterns_dir.glob("*.yaml")):
            value, file_errors = read_yaml(path)
            errors.extend(file_errors)
            if value is not None:
                pattern_sources.append((str(path), value))
    if not pattern_sources:
        if not errors:
            errors.append(Fault(_rel(root, folder / "patterns.yaml"), 1, "patterns",
                                "at least one pattern", "add patterns.yaml or patterns/<topic>.yaml"))
        return None, errors
    for entry in sorted(folder.iterdir(), key=lambda p: p.name):
        if entry.is_file() and entry.name not in {
                "project.yaml", "patterns.yaml", "links.yaml",
                "exceptions.yaml", "debt.yaml", "allowed.yaml", "read.yaml", "checks.py"}:
            errors.append(Fault(_rel(root, entry), 1, "lekalo14",
                                "only the files of the contract in .lekalo14",
                                "move it out or name it as the contract says"))
    if errors and not raw.get("project.yaml"):
        return None, errors
    config = Config(root=root, folder=folder)
    if "project.yaml" in raw:
        config, errors = _read_project(config, raw["project.yaml"], root)
        if errors:
            return None, errors
    if "patterns.yaml" in raw or pattern_sources:
        config, errors = _read_patterns(config, pattern_sources, root, errors)
    else:
        errors.append(Fault(_rel(root, folder / "patterns.yaml"), 1, "patterns",
                            "at least one pattern", "add patterns.yaml"))
    if "links.yaml" in raw:
        config, errors = _read_links(config, raw["links.yaml"], root, errors)
    if "exceptions.yaml" in raw:
        config, errors = _read_keyed(config, "exceptions", raw["exceptions.yaml"], root, errors)
    if "debt.yaml" in raw:
        config, errors = _read_keyed(config, "debt", raw["debt.yaml"], root, errors)
    if "allowed.yaml" in raw:
        config, errors = _read_keyed(config, "allowed", raw["allowed.yaml"], root, errors)
    if "read.yaml" in raw and isinstance(raw["read.yaml"], YMap):
        for page, fingerprint in raw["read.yaml"].items():
            if isinstance(fingerprint, str) and fingerprint:
                config.read_fingerprints[str(page)] = str(fingerprint)
    if config.format != NEWEST_FORMAT:
        return None, errors
    config, errors = _step2(config, root, errors)
    return config, errors


def _rel(root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(path)


def _suggest(name: str, candidates) -> str | None:
    """Did you mean: exact prefix or one letter, first by name, never a guess."""
    def one_letter(a: str, b: str) -> bool:
        if abs(len(a) - len(b)) > 1:
            return False
        if len(a) == len(b):
            return sum(x != y for x, y in zip(a, b)) == 1
        short, long_ = (a, b) if len(a) < len(b) else (b, a)
        return sum(x != y for x, y in zip(short, long_)) <= 1 and long_.startswith(short[:1]) is not None and _deletion(short, long_)
    def _deletion(short: str, long_: str) -> bool:
        i = j = skipped = 0
        while i < len(short) and j < len(long_):
            if short[i] == long_[j]:
                i += 1
                j += 1
            elif skipped:
                return False
            else:
                skipped = True
                j += 1
        return True
    close = [c for c in sorted(candidates) if one_letter(name, c)]
    if close:
        return close[0]
    good = [c for c in sorted(candidates)
            if c.startswith(name) or name.startswith(c)]
    return good[0] if good else None


def _check_fields(value, context: str, file: str, errors: list[Fault], prefix: str = "") -> None:
    specs = FIELDS[context]
    if not isinstance(value, YMap):
        errors.append(Fault(file, value.line if hasattr(value, "line") else 1, prefix or context,
                            "a mapping of fields", "write it as a mapping"))
        return
    known = {spec.name for spec in specs}
    for key in value:
        if key not in known:
            line = value.key_lines.get(key, value.line)
            guess = _suggest(key, known)
            expected = f"a known field{', did you mean ' + repr(guess) if guess else ''}"
            errors.append(Fault(file, line, prefix or context, expected,
                                f"remove {key!r} or rename it"))
    for spec in specs:
        if spec.required and spec.name not in value:
            errors.append(Fault(file, value.line, prefix or context,
                                f"the {spec.name!r} field", f"add {spec.name}: ..."))


def _as_list(value) -> list:
    if isinstance(value, YList):
        return list(value)
    return [value]


def _kind(value, kind: str, file: str, line: int, errors: list[Fault]):
    if kind == "text":
        if isinstance(value, str):
            return str(value)
        errors.append(Fault(file, line, "value", "a text value", "write it as text"))
        return None
    if kind == "int":
        if isinstance(value, str) and re.fullmatch(r"-?\d+", str(value)):
            return int(value)
        errors.append(Fault(file, line, "value", "a whole number", "write a number"))
        return None
    if kind == "bool":
        if isinstance(value, str) and str(value) in ("yes", "true"):
            return True
        if isinstance(value, str) and str(value) in ("no", "false"):
            return False
        errors.append(Fault(file, line, "value", "yes or no", "write yes or no"))
        return None
    if kind == "path":
        try:
            return gaps_path(str(value))
        except GapError as exc:
            errors.append(Fault(file, line, "value", str(exc), "fix the path"))
            return None
    if kind == "line":
        try:
            return gaps_line(str(value))
        except GapError as exc:
            errors.append(Fault(file, line, "value", str(exc), "fix the line"))
            return None
    return value


def _line_of(value) -> int:
    return getattr(value, "line", 1)


def _read_project(config: Config, value, root: Path):
    file = _rel(root, config.folder / "project.yaml")
    errors: list[Fault] = []
    if not isinstance(value, YMap):
        return config, [Fault(file, 1, "project", "a mapping", "write fields under project.yaml")]
    _check_fields(value, "project", file, errors)
    fmt = _kind(value.get("format"), "int", file,
                value.key_lines.get("format", value.line), errors)
    if isinstance(fmt, int):
        config.format = fmt
        if fmt < 1:
            errors.append(Fault(file, value.key_lines.get("format", value.line), "format",
                                "format 1 or newer", "write format: 1"))
        elif fmt > NEWEST_FORMAT:
            errors.append(Fault(file, value.key_lines.get("format", value.line), "format",
                                f"a package that knows format {fmt}",
                                f"update the package: it knows format {NEWEST_FORMAT}"))
    if "ignore" in value:
        for entry in _as_list(value["ignore"]):
            if not isinstance(entry, YMap):
                errors.append(Fault(file, _line_of(entry), "ignore",
                                    "a mapping with files and why", "write one mapping per ignore"))
                continue
            _check_fields(entry, "ignore", file, errors)
            files = []
            for item in _as_list(entry.get("files", [])):
                got = _kind(item, "path", file, _line_of(item), errors)
                if got is not None:
                    files.append(got)
            why = entry.get("why")
            config.ignore.append({"files": files, "why": str(why) if why is not None else "",
                                  "line": entry.line})
    return config, errors


def _convert_pattern(name: str, value, file: str, root: Path, errors: list[Fault]) -> dict | None:
    if not isinstance(value, YMap):
        errors.append(Fault(file, 1, name, "a mapping of fields",
                            "write why, files and requirements for the pattern"))
        return None
    _check_fields(value, "pattern", file, errors, prefix=name)
    out: dict = {"name": name, "why": str(value.get("why", "")), "file": file,
                 "line": value.line, "requirements": [], "builtin": False}
    files = []
    for item in _as_list(value.get("files")) if "files" in value else []:
        got = _kind(item, "path", file, _line_of(item), errors)
        if got is not None:
            files.append(got)
    if "files" in value and not files and not errors:
        errors.append(Fault(file, value.key_lines.get("files", value.line), name,
                            "at least one path", "write files: ..."))
    out["files"] = files
    excepts = []
    for item in _as_list(value.get("except")) if "except" in value else []:
        got = _kind(item, "path", file, _line_of(item), errors)
        if got is not None:
            excepts.append(got)
    out["except"] = excepts
    for zone in ZONE_FIELDS:
        if zone not in value:
            continue
        for item in _as_list(value.get(zone)):
            if isinstance(item, YMap):
                key, val = next(iter(item.items()), ("", ""))
                errors.append(Fault(file, _line_of(item), name,
                                    f"a line, not a table {key!r}",
                                    f'write it in quotes: "{key}: {val}"'))
                continue
            got = _kind(item, "line", file, _line_of(item), errors)
            if got is not None:
                out["requirements"].append({"zone": zone, "gap": got, "never": False,
                                            "advice": False, "line": _line_of(item)})
    for flag, key in (("never", "never"), ("advice", "advice")):
        sub = value.get(key)
        if sub is None:
            continue
        if not isinstance(sub, YMap):
            errors.append(Fault(file, _line_of(sub), name, "a mapping of zones",
                                f"write {key} as a mapping of text, docstring, code"))
            continue
        _check_fields(sub, "zones", file, errors, prefix=name)
        for zone in ZONE_FIELDS:
            if zone not in sub:
                continue
            for item in _as_list(sub.get(zone)):
                got = _kind(item, "line", file, _line_of(item), errors)
                if got is not None:
                    out["requirements"].append({"zone": zone, "gap": got,
                                                "never": key == "never",
                                                "advice": key == "advice",
                                                "line": _line_of(item)})
    out["empty"] = bool(_kind(value.get("empty"), "bool", file,
                              value.key_lines.get("empty", value.line), errors)) if "empty" in value else False
    check = value.get("check")
    out["check"] = str(check) if isinstance(check, str) else None
    out["type"] = str(value.get("type")) if isinstance(value.get("type"), str) else ""
    out["type_fields"] = {}
    out["uses"] = None
    out["todo_faults"] = []
    if out["type"] not in TYPES:
        errors.append(Fault(file, value.key_lines.get("type", value.line), name,
                            "a type: code, test, page, config, data or free",
                            "write the type of the pattern"))
    why = str(value.get("why", ""))
    if "TODO" in why:
        out["todo_faults"].append(Fault(file, value.key_lines.get("why", value.line), name,
                                        "a real why, not TODO", "answer the why",
                                        soft=True, category="patterns"))
    for field_name in TYPE_FIELDS:
        if field_name not in value:
            if out["type"] in TYPES and field_name in TYPES[out["type"]]:
                errors.append(Fault(file, value.line, name,
                                    f"the {field_name!r} field of type {out['type']}",
                                    f"fill {field_name}, or answer none, with a reason"))
            continue
        out["type_fields"][field_name] = _type_field(field_name, value[field_name],
                                                     file, name, errors, out["todo_faults"])
    if "uses" not in value and out["type"] in TYPES and "uses" in TYPES[out["type"]]:
        errors.append(Fault(file, value.line, name,
                            "the 'uses' field of type code",
                            "fill uses, or answer none, with a reason"))
    if "uses" in value:
        out["uses"] = _uses(value["uses"], file, name, errors)
    return out


def _is_none(value) -> bool:
    return isinstance(value, str) and value.strip().startswith("none,")


def _type_field(field_name: str, value, file: str, name: str, errors: list[Fault],
                todo_faults: list[Fault]) -> dict:
    """One demanded field: a path with gaps, or `none, <reason>`."""
    line = _line_of(value)
    if isinstance(value, str) and value.strip() == "none":
        errors.append(Fault(file, line, name, f"a reason after {field_name}: none,",
                            "write why the field does not apply"))
        return {"path": None, "none": "", "line": line}
    if _is_none(value):
        reason = value.strip()[len("none,"):].strip()
        if not reason:
            errors.append(Fault(file, line, name, f"a reason after {field_name}: none,",
                                "write why the field does not apply"))
        elif "TODO" in reason:
            todo_faults.append(Fault(file, line, name, f"a real reason for {field_name}, not TODO",
                                     "answer the reason", soft=True, category="patterns"))
        return {"path": None, "none": reason, "line": line}
    if field_name == "read_by":
        if isinstance(value, str) and value.strip():
            return {"path": None, "pattern": value.strip(), "line": line}
        errors.append(Fault(file, line, name, "the pattern that reads it",
                            "write the pattern name"))
        return {"path": None, "pattern": "", "line": line}
    got = _kind(value, "path", file, line, errors)
    return {"path": got, "none": None, "line": line}


def _uses(value, file: str, name: str, errors: list[Fault]) -> list[str] | None:
    """The patterns a code file may import; `none, <reason>` means unrestricted."""
    if _is_none(value):
        return None
    out: list[str] = []
    for item in _as_list(value):
        if not isinstance(item, str) or not item.strip():
            errors.append(Fault(file, _line_of(item), name, "a pattern name",
                                "write the pattern it may import"))
            continue
        out.append(item.strip())
    return out


def _read_patterns(config: Config, sources, root: Path, errors: list[Fault]):
    for source, value in sources:
        file = _rel(root, config.folder / source) if not Path(source).is_absolute() else source
        if not isinstance(value, YMap):
            errors.append(Fault(file, 1, "patterns", "a mapping of patterns",
                                "write one pattern per key"))
            continue
        for name, definition in value.items():
            if name in config.patterns:
                errors.append(Fault(file, value.key_lines.get(name, value.line), name,
                                    "one definition per pattern", "keep one pattern of this name"))
                continue
            converted = _convert_pattern(str(name), definition, file, root, errors)
            if converted is not None:
                config.patterns[str(name)] = converted
                config.todo_faults.extend(converted.pop("todo_faults", []))
    _load_builtins(config, root, errors)
    return config, errors


def _load_builtins(config: Config, root: Path, errors: list[Fault]):
    builtin_dir = Path(__file__).resolve().parent / "builtin"
    if not builtin_dir.is_dir():
        return
    for path in sorted(builtin_dir.glob("*.yaml")):
        value, file_errors = read_yaml(path)
        if file_errors:
            errors.extend(file_errors)
            continue
        if isinstance(value, YMap):
            for name, definition in value.items():
                if str(name) in config.patterns:
                    if str(name) in FIXED_BUILTINS:
                        errors.append(Fault(str(path), value.key_lines.get(str(name), value.line),
                                            str(name), "a built-in pattern that stays",
                                            "drop the project pattern of this name"))
                    continue
                converted = _convert_pattern(str(name), definition, str(path), root, errors)
                if converted is not None:
                    converted["builtin"] = True
                    config.patterns[str(name)] = converted
                    config.todo_faults.extend(converted.pop("todo_faults", []))


def _read_links(config: Config, value, root: Path, errors: list[Fault]):
    file = _rel(root, config.folder / "links.yaml")
    if not isinstance(value, YMap):
        errors.append(Fault(file, 1, "links", "a mapping of links",
                            "write 'from -> to: path' entries"))
        return config, errors
    for key, entry in value.items():
        line = value.key_lines.get(str(key), value.line)
        match = re.fullmatch(r"(\S+) (?:->|<->) (\S+)", str(key))
        if not match:
            errors.append(Fault(file, line, str(key), "from -> to or from <-> to",
                                "write the two pattern names with -> or <->"))
            continue
        link: dict = {"from": match.group(1), "to": match.group(2),
                      "back": "<->" in str(key), "file": file, "line": line,
                      "path": None, "line_gap": None, "why": ""}
        if isinstance(entry, str):
            link["path"] = _kind(entry, "path", file, _line_of(entry), errors)
        elif isinstance(entry, YMap):
            _check_fields(entry, "link", file, errors, prefix=str(key))
            link["path"] = _kind(entry.get("path"), "path", file,
                                 entry.key_lines.get("path", entry.line), errors)
            if "line" in entry:
                link["line_gap"] = _kind(entry.get("line"), "line", file,
                                         entry.key_lines.get("line", entry.line), errors)
            link["why"] = str(entry.get("why", ""))
        else:
            errors.append(Fault(file, _line_of(entry), str(key), "a path or a mapping",
                                "write the target path"))
        config.links.append(link)
    return config, errors


def _read_keyed(config: Config, kind: str, value, root: Path, errors: list[Fault]):
    file = _rel(root, config.folder / f"{kind}.yaml")
    target = {"exceptions": config.exceptions, "debt": config.debt, "allowed": config.allowed}[kind]
    if not isinstance(value, YMap):
        errors.append(Fault(file, 1, kind, "a mapping of files",
                            "write one file per key"))
        return config, errors
    for path, faults in value.items():
        if not isinstance(faults, YMap):
            errors.append(Fault(file, _line_of(faults), str(path), "a mapping of faults",
                                "write fault names with a reason or a number"))
            continue
        bucket: dict[str, tuple] = {}
        for fault_name, item in faults.items():
            if kind in ("exceptions", "allowed"):
                if not isinstance(item, str) or not str(item).strip():
                    errors.append(Fault(file, faults.key_lines.get(str(fault_name), faults.line),
                                        str(path), "a reason", "write why the fault is allowed"))
                    continue
                bucket[str(fault_name)] = (str(item), faults.key_lines.get(str(fault_name), faults.line))
            else:
                if isinstance(item, str) and str(item).strip():
                    bucket[str(fault_name)] = (str(item), faults.key_lines.get(str(fault_name), faults.line))
                else:
                    errors.append(Fault(file, faults.key_lines.get(str(fault_name), faults.line),
                                        str(path), "what is wrong", "write the target or the line"))
        target[str(path)] = bucket
    return config, errors


def _prove(gap) -> bool:
    made = re.sub(r"\{([^{}]*)\}", "x", gap.raw)
    made = made.replace("*", "x")
    if gap.match(made) is None:
        return False
    first_fixed = next((i for i, ch in enumerate(gap.raw)
                        if ch not in "{*}" and not (i > 0 and gap.raw[i - 1] == "{")), None)
    if first_fixed is not None and gap.match(made[:first_fixed] + made[first_fixed + 1:]) is not None:
        return False
    return True


def _pattern_names(pattern: dict) -> set[str]:
    names: set[str] = set()
    for gap in pattern.get("files", []):
        names.update(gap.names)
    for req in pattern.get("requirements", []):
        names.update(req["gap"].names)
    return names


def _step2(config: Config, root: Path, errors: list[Fault]):
    while config.format < NEWEST_FORMAT:
        step = LIFT.get(config.format)
        if step is None:
            break
        step(config)
        config.format += 1
    known = set(config.patterns) | {"doc"}
    linked: set[str] = set()
    for link in config.links:
        linked.update((link["from"], link["to"]))
        for side in ("from", "to"):
            if link[side] not in known:
                errors.append(Fault(link["file"], link["line"], f"{link['from']} -> {link['to']}",
                                    f"a pattern named {link[side]!r}", "add the pattern or fix the name"))
        if link["path"] is not None and link["to"] == "doc" and not link["path"].raw.endswith(".md"):
            errors.append(Fault(link["file"], link["line"], f"{link['from']} -> doc",
                                "a Markdown page", "point the link at a .md page"))
        source = config.patterns.get(link["from"])
        if source is None or link["path"] is None:
            continue
        fillable = _pattern_names(source)
        for gap in (link["path"], link["line_gap"]):
            if gap is None:
                continue
            for name in gap.names:
                if name not in fillable:
                    errors.append(Fault(link["file"], link["line"], f"{link['from']} -> {link['to']}",
                                        f"a name {name!r} from {link['from']}",
                                        "name it in the file path or in a line of the pattern"))
    for name, pattern in config.patterns.items():
        if pattern.get("builtin"):
            continue
        if pattern.get("type") not in ("free", "page"):
            for gap in pattern.get("files", []):
                if gap.raw in ("**", "**/*", "*", "**/*.py", "**/*.md"):
                    errors.append(Fault(pattern["file"], pattern["line"], name,
                                        "a tighter path than " + gap.raw,
                                        "name the folder the files live in", soft=True))
        fillable = _pattern_names(pattern)
        for field_name, field in pattern.get("type_fields", {}).items():
            if field.get("path") is not None:
                for gap_name in field["path"].names:
                    if gap_name not in fillable:
                        errors.append(Fault(pattern["file"], field["line"], name,
                                            f"a name {gap_name!r} from {name}",
                                            "name it in the file path or in a line of the pattern"))
            if field_name == "read_by" and field.get("pattern") \
                    and field["pattern"] not in config.patterns:
                errors.append(Fault(pattern["file"], field["line"], name,
                                    f"a pattern named {field['pattern']!r}",
                                    "add the pattern or fix the name"))
        for used in pattern.get("uses") or []:
            if used not in config.patterns:
                errors.append(Fault(pattern["file"], pattern["line"], name,
                                    f"a pattern named {used!r} in uses",
                                    "add the pattern or fix the name"))
        for req in pattern["requirements"]:
            if not _prove(req["gap"]):
                errors.append(Fault(pattern["file"], req["line"], name,
                                    "a line that proves itself",
                                    "make the line accept a made text and fail without it"))
        if not pattern["requirements"] and pattern.get("type") not in ("free", "page") \
                and not pattern["check"] \
                and not pattern["empty"] and name not in linked and not pattern["type_fields"]:
            errors.append(Fault(pattern["file"], pattern["line"], name,
                                "a requirement, a link or a type field",
                                "check something, link something or fill a type field"))
    for name, pattern in config.patterns.items():
        if pattern.get("check"):
            _check_function(config, name, pattern, root, errors)
    return config, errors


def _check_function(config: Config, name: str, pattern: dict, root: Path, errors: list[Fault]):
    func_name = pattern["check"]
    path = config.folder / "checks.py"
    if not path.is_file():
        errors.append(Fault(pattern["file"], pattern["line"], name,
                            "a .lekalo14/checks.py file", "add the check function there"))
        return
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("lekalo14_checks", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    except Exception as exc:  # noqa: BLE001
        errors.append(Fault(str(path), 1, func_name, "a checks.py that loads",
                            f"fix it ({type(exc).__name__})"))
        return
    func = getattr(module, func_name, None)
    if not callable(func):
        errors.append(Fault(str(path), 1, func_name, "a function of this name",
                            "add the function to checks.py"))
        return
    if not (func.__doc__ and func.__doc__.strip()):
        errors.append(Fault(str(path), 1, func_name, "a docstring as the reason",
                            "write the reason as the function docstring"))
    bad = getattr(module, f"{func_name}_BAD", None)
    if not isinstance(bad, str) or not bad:
        errors.append(Fault(str(path), 1, func_name, f"a {func_name}_BAD text",
                            "write the text the function must catch"))
        return
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        sample = Path(tmp) / "sample.py"
        sample.write_text(bad, encoding="utf-8")
        try:
            found = func(sample)
        except Exception as exc:  # noqa: BLE001
            errors.append(Fault(str(path), 1, func_name, "a check that runs",
                                f"fix it ({type(exc).__name__})"))
            return
        if not found:
            errors.append(Fault(str(path), 1, func_name, "a fault for the BAD text",
                                "make the function catch the BAD text"))
