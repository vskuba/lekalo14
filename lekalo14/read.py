"""Read YAML as text with line numbers: every scalar a Text, no tags, no anchors."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from .colour import _one_line


@dataclass
class Error:
    """One error: file, line, what was expected and how to fix it."""

    file: str
    line: int
    name: str
    expected: str
    fix: str
    soft: bool = False
    category: str = "structure"
    detail: str = ""
    system: bool = False
    raw: bool = False
    line_rule: bool = False
    group: tuple = ()  # (whose, what to do, [(path, text)]): printed together by grouped()

    def __str__(self) -> str:
        if self.raw:
            return _one_line(f"{self.file}:{self.line}  {self.expected}")
        if self.line_rule:
            return _one_line(f"{self.file}:{self.line}  {self.name}: {self.fix}")
        return _one_line(
            f"{self.file}:{self.line}  {self.name}: expected {self.expected}. Fix: {self.fix}")


class Text(str):
    """A YAML scalar kept as text, with the line it was read from."""

    def __new__(cls, value: str, line: int = 1):
        obj = super().__new__(cls, value)
        obj.line = line
        return obj


class YMap(dict):
    """A YAML mapping with the line of each key."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.line = 1
        self.key_lines: dict[str, int] = {}


class YList(list):
    """A YAML sequence with its line."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.line = 1


class YamlError(Exception):
    """One YAML problem: line, expected, and the corrected line to write."""

    def __init__(self, line: int, expected: str, fix: str):
        super().__init__(expected)
        self.line, self.expected, self.fix = line, expected, fix


def read_yaml(path: Path, name: str | None = None):
    """Read one YAML file; return (value, errors) with the parser's own reason."""
    label = name or str(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        return None, [Error(label, 1, "yaml", f"a readable file ({type(exc).__name__})",
                            "make the file readable")]
    for error in _slip_scan(path, text, _COMMENT_SLIPS):
        return None, [Error(label, error.line, "yaml", error.expected, error.fix)]
    value, error = _parse_text(path, text, label)
    if error is not None or not isinstance(value, (dict, type(None))):
        # Comment slips are checked before YAML; other slips only when YAML cannot read.
        for error in _slip_scan(path, text, _SLIPS):
            return None, [Error(label, error.line, "yaml", error.expected, error.fix)]
    return (value, []) if error is None else (None, [error])


def _text_of_bytes(data: bytes) -> tuple[str | None, str | None]:
    """The UTF-8 text of bytes with folded line ends, or None and what it must be instead."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None, "UTF-8 text"
    if "\x00" in text:
        return None, "text without NUL bytes"
    return text.replace("\r\n", "\n").replace("\r", "\n"), None


def _parse_text(path: Path, text: str, name: str | None = None):
    """The value of a YAML text, or the error with the parser's own reason."""
    label = name or str(path)
    try:
        return _parse_events(yaml.parse(text)), None
    except YamlError as error:
        return None, Error(label, error.line, "yaml", error.expected, error.fix)
    except yaml.YAMLError as exc:
        line = getattr(getattr(exc, "problem_mark", None), "line", 0) + 1
        reason = getattr(exc, "problem", None) or type(exc).__name__
        return None, Error(label, line, "yaml", f"valid YAML: {reason}", "", raw=True)


def _quote(value: str) -> str:
    """The value in double quotes, so YAML reads it as plain text."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _fix_tab(match):
    """Tabs become spaces, in the indent and after a colon or a dash."""
    line = match.string
    line = re.sub(r"^[ \t]*", lambda m: m.group(0).replace("\t", "  "), line, count=1)
    return line.replace(":\t", ": ").replace("-\t", "- ")


def _fix_dash(match):
    """A space after `-` in a list item."""
    return f"{match.group(1)}- {match.group(2)}"


def _fix_colon(match):
    """A space after `:` in a mapping key."""
    return f"{match.group(1)}{match.group(2)}: {match.group(3)}"


def _fix_quote(match):
    """Close a quote opened and never closed on the line."""
    value = match.group(2)
    if value[0] == '"':
        closed = sum(1 for i, ch in enumerate(value)
                     if ch == '"' and (i == 0 or value[i - 1] != "\\"))
    else:
        closed = value.count("'")
    return f"{match.group(1)}{value}{value[0]}" if closed % 2 == 1 else None


def _fix_indicator(match):
    """Quote a value that begins with a YAML sign: `*`, `@`, `%`, or a bracket with text after it."""
    value = match.group(2)
    if value[0] in "*@%" or re.match(r"^(\[[^\]]*\]|\{[^}]*\})\s*[^\s#]", value):
        return f"{match.group(1)}{_quote(value)}"
    return None


def _fix_colon_inside(match):
    """Quote a value with a colon in the middle, so it stays one value."""
    value = match.group(3)
    if ": " in value:
        return f"{match.group(1)}{match.group(2)}: {_quote(value)}"
    return None


def _fix_comment(match):
    """Quote a plain value before a `#`; a closed list or mapping ends where it is seen to end."""
    value = match.group(2)
    if (value[0], value[-1]) in (("[", "]"), ("{", "}")):
        return None
    return f'{match.group(1)}"{value} # {match.group(3)}"'.rstrip()


# A `#` after an unquoted value: YAML reads on without a word and drops the rest as a comment.
_COMMENT_SLIPS = (
    (r"^(\s*(?:-\s*)?[^#\s][^:]*:\s*)(\S[^\"']*?)\s+#\s*(.*)$", "a value before the #",
     _fix_comment),
    (r"^(\s*(?:-\s*)?[^#\s][^:]*:\s*)#\s*(.*)$", "a value before the #",
     lambda m: f'{m.group(1)}"{m.group(2)}"'),
)

# Hand slips, in the order they are tried: (line pattern, expected, corrected line).
_SLIPS = (
    (r"^(?:[ \t]*\t|.*:\t|.*-\t)", "spaces, not a tab", _fix_tab),
    (r"^(\s*)-([A-Za-z_\"'[{*].*)$", "a space after -", _fix_dash),
    (r"^(\s*)([A-Za-z_][^:\s]*):(\S.*)$", "a space after :", _fix_colon),
    (r"^(\s*-\s*)([A-Za-z_][^:\s]*):(\S.*)$", "a space after :", _fix_colon),
    (r"^(\s*(?:-\s*)?(?:[A-Za-z_][^:\s]*:\s*)?)(['\"].*)$", "a closed quote", _fix_quote),
    (r"^(\s*(?:-\s*)?(?:[A-Za-z_][^:\s]*:\s*)?)([*{\[@%].*)$", "a quoted value", _fix_indicator),
    (r"^(\s*)([A-Za-z_][^:]*):\s+([^\"'[{].*)$", "a quoted value", _fix_colon_inside),
)


def _slip_scan(path: Path, text: str, slips) -> list[YamlError]:
    """The first hand slip whose one-line correction the YAML reader accepts."""
    for number, line in enumerate(text.splitlines(), 1):
        for pattern, expected, fix in slips:
            match = re.match(pattern, line)
            if match:
                corrected = fix(match)
                if corrected is not None and _reads_with_line(path, text, number, corrected):
                    return [YamlError(number, expected, f"write it as: {corrected}")]
    return []


def _reads_with_line(path: Path, text: str, number: int, corrected: str) -> bool:
    """Does the file read as a mapping or nothing with this one line replaced?"""
    lines = text.splitlines()
    lines[number - 1] = corrected
    tail = "\n" if text.endswith("\n") else ""
    value, error = _parse_text(path, "\n".join(lines) + tail)
    return error is None and isinstance(value, (dict, type(None)))


def _parse_events(events):
    iterator = iter(events)
    for event in iterator:
        if isinstance(event, (yaml.StreamStartEvent, yaml.DocumentStartEvent)):
            continue
        if isinstance(event, (yaml.DocumentEndEvent, yaml.StreamEndEvent)):
            break
        value, _iterator = _build(event, iterator)
        second = next((one for one in iterator if isinstance(one, yaml.DocumentStartEvent)), None)
        if second is not None:
            raise YamlError(second.start_mark.line + 1, "one description in a file",
                            "remove the line ---, or move what follows it to a file of its own")
        return value
    return None


def _build(event, iterator, depth: int = 0):
    line = event.start_mark.line + 1 if hasattr(event, "start_mark") else 1
    if depth > 200:
        raise YamlError(line, "YAML nesting is too deep", "keep the YAML shallow")
    if isinstance(event, yaml.ScalarEvent):
        if event.anchor is not None:
            raise YamlError(line, "no anchor", "write the value in place, not by reference")
        if event.tag is not None:
            raise YamlError(line, "no tag", "write the plain value")
        return Text(event.value or "", line), iterator
    if isinstance(event, yaml.AliasEvent):
        raise YamlError(line, "no anchor", "write the value in place, not by reference")
    if isinstance(event, yaml.SequenceStartEvent):
        if event.anchor is not None:
            raise YamlError(line, "no anchor", "write the list in place")
        if event.tag is not None:
            raise YamlError(line, "no tag", "write the plain list")
        out: YList = YList()
        out.line = line
        while True:
            nxt = next(iterator)
            if isinstance(nxt, yaml.SequenceEndEvent):
                break
            value, iterator = _build(nxt, iterator, depth + 1)
            out.append(value)
        return out, iterator
    if isinstance(event, yaml.MappingStartEvent):
        if event.anchor is not None:
            raise YamlError(line, "no anchor", "write the mapping in place")
        if event.tag is not None:
            raise YamlError(line, "no tag", "write the plain mapping")
        out: YMap = YMap()
        out.line = line
        while True:
            nxt = next(iterator)
            if isinstance(nxt, yaml.MappingEndEvent):
                break
            key, iterator = _build(nxt, iterator, depth + 1)
            if not isinstance(key, str):
                raise YamlError(line, "a text key", "write keys as plain words")
            if str(key) in out:
                first = out.key_lines.get(str(key), line)
                raise YamlError(key.line, "one value per key",
                                f"keep the one on line {first}, or remove this line")
            out.key_lines[str(key)] = key.line
            value, iterator = _build(next(iterator), iterator, depth + 1)
            if isinstance(value, Text) and value == "":
                raise YamlError(key.line, "a value after the colon",
                                "write the value, or remove the line")
            out[str(key)] = value
        return out, iterator
    raise YamlError(line, "a value", "write a mapping or a list")
