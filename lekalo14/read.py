"""Read YAML as text with line numbers: every scalar a Text, no tags, no anchors."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass
class Fault:
    """One error: file, line, what was expected and how to fix it."""

    file: str
    line: int
    name: str
    expected: str
    fix: str
    soft: bool = False
    category: str = "structure"
    detail: str = ""

    def __str__(self) -> str:
        return f"{self.file}:{self.line} {self.name}: expected {self.expected}. Fix: {self.fix}"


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


class YamlFault(Exception):
    """One YAML problem: line, expected, and the corrected line to write."""

    def __init__(self, line: int, expected: str, fix: str):
        super().__init__(expected)
        self.line, self.expected, self.fix = line, expected, fix


def read_yaml(path: Path):
    """Read one YAML file; return (value, errors) with the parser's own reason."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        return None, [Fault(str(path), 1, "yaml", f"a readable file ({type(exc).__name__})",
                            "make the file readable")]
    for error in _slip_scan(text):
        return None, [Fault(str(path), error.line, "yaml", error.expected, error.fix)]
    try:
        value = _parse_events(yaml.parse(text))
    except YamlFault as fault:
        return None, [Fault(str(path), fault.line, "yaml", fault.expected, fault.fix)]
    except yaml.YAMLError as exc:
        line = getattr(getattr(exc, "problem_mark", None), "line", 0) + 1
        reason = getattr(exc, "problem", None) or type(exc).__name__
        return None, [Fault(str(path), line, "yaml", f"valid YAML: {reason}",
                            "fix the YAML, one mapping per file")]
    return value, []


def _slip_scan(text: str) -> list[YamlFault]:
    """A `#` after an unquoted value: YAML would take the rest for a comment."""
    out: list[YamlFault] = []
    for number, line in enumerate(text.splitlines(), 1):
        match = re.match(r"^(\s*(?:-\s*)?[^#\s][^:]*:\s*)(\S[^\"']*?)\s+#\s*(.*)$", line)
        if match:
            prefix, value, rest = match.groups()
            corrected = f'{prefix}"{value} # {rest}"'.rstrip()
            out.append(YamlFault(number, "a value before the #",
                                 f"write it as: {corrected}"))
        elif re.match(r"^(\s*(?:-\s*)?[^#\s][^:]*:\s*)#\s*(.*)$", line):
            prefix, rest = re.match(r"^(\s*(?:-\s*)?[^#\s][^:]*:\s*)#\s*(.*)$", line).groups()
            out.append(YamlFault(number, "a value before the #",
                                 f'write it as: {prefix}"{rest}"'))
    return out[:1]


def _parse_events(events):
    iterator = iter(events)
    for event in iterator:
        if isinstance(event, (yaml.StreamStartEvent, yaml.DocumentStartEvent)):
            continue
        if isinstance(event, yaml.DocumentEndEvent):
            break
        value, _iterator = _build(event, iterator)
        return value
    return None


def _build(event, iterator):
    line = event.start_mark.line + 1 if hasattr(event, "start_mark") else 1
    if isinstance(event, yaml.ScalarEvent):
        if event.anchor is not None:
            raise YamlFault(line, "no anchor", "write the value in place, not by reference")
        if event.tag is not None:
            raise YamlFault(line, "no tag", "write the plain value")
        return Text(event.value or "", line), iterator
    if isinstance(event, yaml.AliasEvent):
        raise YamlFault(line, "no anchor", "write the value in place, not by reference")
    if isinstance(event, yaml.SequenceStartEvent):
        if event.anchor is not None:
            raise YamlFault(line, "no anchor", "write the list in place")
        out: YList = YList()
        out.line = line
        while True:
            nxt = next(iterator)
            if isinstance(nxt, yaml.SequenceEndEvent):
                break
            value, iterator = _build(nxt, iterator)
            out.append(value)
        return out, iterator
    if isinstance(event, yaml.MappingStartEvent):
        if event.anchor is not None:
            raise YamlFault(line, "no anchor", "write the mapping in place")
        out: YMap = YMap()
        out.line = line
        while True:
            nxt = next(iterator)
            if isinstance(nxt, yaml.MappingEndEvent):
                break
            key, iterator = _build(nxt, iterator)
            if not isinstance(key, str):
                raise YamlFault(line, "a text key", "write keys as plain words")
            if str(key) in out:
                first = out.key_lines.get(str(key), line)
                raise YamlFault(key.line, "one value per key",
                                f"keep the one on line {first}, or remove this line")
            out.key_lines[str(key)] = key.line
            value, iterator = _build(next(iterator), iterator)
            if isinstance(value, Text) and value == "":
                raise YamlFault(key.line, "a value after the colon",
                                "write the value, or remove the line")
            out[str(key)] = value
        return out, iterator
    raise YamlFault(line, "a value", "write a mapping or a list")
