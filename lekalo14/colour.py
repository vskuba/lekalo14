"""Colours of the terminal output: the same text, painted only for a person who looks at it."""
from __future__ import annotations

import os
import re
import sys

RED, GREEN, YELLOW, BLUE, BOLD, GREY = "1;31", "32", "33", "94", "1", "90"
GREEN_BOLD = "1;32"
_INDENT = " " * 12
_RULE_HEAD = re.compile(r"^( {9}(?: {3})?)(BEFORE, |AFTER, |The rule, )(\S+):$")
VIOLET = "38;5;141"  # a file of the project; a file of the rules is blue
ORANGE = "1;38;5;208"  # only the command a person copies
_HEADS = {"OK": GREEN, "permitted": GREEN, "ERRORS": RED, "STOPPED": RED, "LOST": RED,
          "WARNING": YELLOW, "warning:": YELLOW, "lock": GREY, "files": GREY, "note": GREY,
          "time:": GREY}
_KEEP_HEAD = re.compile(r"^( +1\. Keep the rule\. .* back into )(\S+):$")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069\u2028\u2029\ud800-\udfff]")
_LINE_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069\u2028\u2029\ud800-\udfff]")
_CONSENT = re.compile(r"^ +(export )?LEKALO14_CONSENT=\S+.*$")
_PLACE = re.compile(r"^( *(?:or )?)(\S+:\d+|\S+\.\w+)(  )")
_TREE_ROW = re.compile(r"^( *(?:or )?)([a-z][a-z0-9_]*)([?+*]?  +)(\S*[/.]\S*(?: or \S+)*)$")
_TREE_HEAD = re.compile(r"^( *(?:or )?)([a-z][a-z0-9_]*)([?+*]?: .*)$")
_MAP_LINE = re.compile(r"^(.*?)(  \d+ patterns?, \d+ demands?)$")
_NOTE_FILE = re.compile(
    r"(\.lekalo14/[\w./-]+|(?:[\w.-]+/)+[\w.-]+|"
    r"[\w.-]+\.(?:py|md|sh|txt|yaml|yml|json|ini|toml|cfg|js|ts|css|html|svg|"
    r"png|jpg|jpeg|gif|pdf|lock|rst))")


def say(text: str) -> None:
    """Print text; painted when stdout is a terminal, never with control characters of a project."""
    text = _CONTROL.sub(lambda match: f"\\x{ord(match.group()):02x}", text)
    print(paint(text) if wanted() else text)


def wanted() -> bool:
    """Whether a person looks at the output: a terminal, or FORCE_COLOR; NO_COLOR wins."""
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    return sys.stdout.isatty() and os.environ.get("TERM") != "dumb"


def paint(text: str) -> str:
    """The same text with colour codes; without the codes it is the text again."""
    painted, in_rule, coming, column = [], False, False, len(_INDENT)
    lines = text.split("\n")
    for number, line in enumerate(lines):
        if _in_tree(lines, number):
            found = _TREE_HEAD.match(line)
            painted.append(found.group(1) + _ink(found.group(2), BLUE) + found.group(3))
            continue
        head = _RULE_HEAD.match(line)
        keep = _KEEP_HEAD.match(line)
        if keep:
            painted.append(keep.group(1) + _ink(keep.group(2), BLUE) + ":")
            coming, column = True, len(_INDENT)
            continue
        if head:
            column = len(head.group(1))
            painted.append(head.group(1) + _ink(head.group(2), BOLD) + _ink(head.group(3), BLUE) + ":")
        else:
            painted.append(_rule_line(line, column) if in_rule and line else _line(line))
        in_rule = coming if not line else in_rule or bool(head)
        coming = False
    return "\n".join(painted)


def _in_tree(lines: list[str], number: int) -> bool:
    """Whether a line names a design pattern: files or another one stand under it."""
    line, under = lines[number], "".join(lines[number + 1:number + 2])
    return bool(_TREE_HEAD.match(line)) and len(under) - len(under.lstrip()) > len(line) - len(line.lstrip()) \
        and (bool(_TREE_ROW.match(under)) or _in_tree(lines, number + 1))


def _one_line(text: str) -> str:
    """One safe line: every control character becomes a backslash-x code."""
    return _LINE_CONTROL.sub(lambda match: f"\\x{ord(match.group()):02x}", text)


def _rule_line(line: str, column: int) -> str:
    """One line of a rule: what stays is green, what goes is red, what comes is bold green."""
    mark = line[column:column + 1]
    indent = len(line) - len(line.lstrip())
    code = {"-": RED, "+": GREEN_BOLD}.get(mark, GREEN)
    return line[:indent] + _ink(line[indent:], code)


def _line(line: str) -> str:
    """One painted line: its first word, its place and the command to copy."""
    if _CONSENT.match(line):
        indent = len(line) - len(line.lstrip())
        return line[:indent] + _ink(line[indent:], ORANGE)
    if line.lstrip().startswith("ATTENTION! "):
        before, after = line.split("ATTENTION!", 1)
        return before + _ink("ATTENTION!", RED) + _ink(after, BOLD)
    head = line.split(" ", 1)[0]
    if head in _HEADS:
        rest = line[len(head):]
        if head == "files" and line.endswith(": OK"):
            return _ink(line[:-2], GREY) + _ink("OK", GREEN)
        if _HEADS[head] == GREY:
            if head == "note":
                return _note(line)
            return _ink(line, GREY)
        if head in ("STOPPED", "WARNING"):
            return _ink(head, _HEADS[head]) + _ink(rest, BOLD)
        if head == "warning:":
            return _ink(head, YELLOW) + " " + _line(rest[1:])
        return _ink(head, _HEADS[head]) + _names(_quoted(rest))
    if line.startswith("wrote: "):
        return "wrote: " + _paths(line[len("wrote: "):])
    if line.startswith("left alone: "):
        return "left alone: " + _file(line[len("left alone: "):])
    if line.startswith("no pattern for "):
        return "no pattern for " + _file(line[len("no pattern for "):])
    mapped = _MAP_LINE.match(line)
    if mapped:
        return _file(mapped.group(1)) + mapped.group(2)
    row = _TREE_ROW.match(line)
    if row:
        return row.group(1) + _ink(row.group(2), BLUE) + row.group(3) \
            + " or ".join(_file(path) for path in row.group(4).split(" or "))
    place = _PLACE.match(line)
    if place:
        rest = _pattern(_quoted(line[place.end(2):]))
        return place.group(1) + _file(place.group(2)) + rest
    return line


def _paths(text: str) -> str:
    """A comma-separated list of written files; the word nothing stays plain."""
    if text == "nothing":
        return text
    return ", ".join(_file(name) for name in text.split(", "))


def _note(line: str) -> str:
    """A note keeps its grey, but the files it names get their own colours."""
    head = re.match(r"^(note +)(.*)$", line, re.S)
    if not head:
        return _ink(line, GREY)
    pieces, place = [], 0
    for match in _NOTE_FILE.finditer(head.group(2)):
        pieces.append(_ink(head.group(2)[place:match.start()], GREY))
        pieces.append(_file(match.group(1)))
        place = match.end()
    pieces.append(_ink(head.group(2)[place:], GREY))
    return _ink(head.group(1), GREY) + "".join(pieces)


def _quoted(text: str) -> str:
    """The rule in quotes stands out from the sentence around it."""
    return re.sub(r'"[^"]*"', lambda match: _ink(match.group(), YELLOW), text)


def _names(text: str) -> str:
    """The files of a lost rule and the name of its pattern."""
    text = re.sub(r"^( +\d+ files \()([^()]+)(\):)",
                  lambda match: match.group(1)
                  + ", ".join(_file(name) for name in match.group(2).split(", ")) + match.group(3),
                  text)
    text = re.sub(r"^( +)(\S+)(: | is deleted)",
                  lambda match: match.group(1) + _file(match.group(2)) + match.group(3), text)
    return _pattern(text)


def _pattern(text: str) -> str:
    """The name of a pattern at the end of a line."""
    return re.sub(r"\(pattern (\S+)\)$",
                  lambda match: f"(pattern {_ink(match.group(1), BLUE)})", text)


def _file(name: str) -> str:
    """A file: the rules in one colour, the code of the project in another."""
    return _ink(name, BLUE if name.startswith(".lekalo14") else VIOLET)


def _ink(text: str, code: str) -> str:
    """Text between a colour code and the reset."""
    return f"\x1b[{code}m{text}\x1b[0m" if text else text
