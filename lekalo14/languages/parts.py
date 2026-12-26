"""The common algorithm every language shares: split one file into places.

No name of a language stands here; a language comes as an argument and answers
through its own ways, and the common steps call them.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache


class CannotTakeApart(Exception):
    """A file cannot be split into places, with the line that stops it."""

    def __init__(self, line: int, expected: str, fix: str):
        super().__init__(expected)
        self.line = line
        self.expected = expected
        self.fix = fix


@dataclass
class Places:
    """The four texts of one file; code is None for a file without code."""

    comment: str
    code: str | None
    text: str
    anywhere: str
    language: Language


@dataclass
class Span:
    """One part of a file and the inner text that belongs to its own place."""

    kind: str
    start: int
    end: int
    inner_start: int = 0
    inner_end: int = 0


def blank(value: str) -> str:
    """The same text with every character replaced by a space, line breaks kept."""
    parts = []
    for line in value.splitlines(keepends=True):
        if line.endswith("\r\n"):
            parts.append(" " * (len(line) - 2) + "\r\n")
        elif line.endswith(("\n", "\r")):
            parts.append(" " * (len(line) - 1) + line[-1])
        else:
            parts.append(" " * len(line))
    return "".join(parts)


def line_of(text: str, index: int) -> int:
    """The one-based line number of a character index."""
    return text.count("\n", 0, index) + 1


def strip_comment_marks(value: str) -> str:
    """Take the leading star off every line of a block comment body."""
    if "*" not in value:
        return value
    lines = []
    for line in value.split("\n"):
        stripped = line.lstrip()
        if stripped.startswith("*") and (len(stripped) == 1 or stripped[1].isspace()):
            line = line[:len(line) - len(stripped)] + stripped[1:]
        lines.append(line)
    return "\n".join(lines)


def span_pieces(span: Span, text: str, blank_text: str, has_code: bool):
    """The comment, code and plain pieces of one span, by its kind."""
    whole = text[span.start:span.end]
    blank = blank_text[span.start:span.end]
    if span.kind in ("comment", "string"):
        inner = text[span.inner_start:span.inner_end]
        marked = blank_text[span.start:span.inner_start] + inner \
            + blank_text[span.inner_end:span.end]
        if span.kind == "string":
            quoted = text[span.start:span.inner_start] \
                + blank_text[span.inner_start:span.inner_end] \
                + text[span.inner_end:span.end]
        else:
            quoted = blank
    else:
        marked = quoted = blank
    comment = marked if span.kind == "comment" else blank
    code = None
    if has_code:
        if span.kind == "string":
            code = quoted
        elif span.kind == "code":
            code = whole
        else:
            code = blank
    if span.kind == "text":
        plain = whole
    elif span.kind == "string":
        plain = marked if has_code else whole
    else:
        plain = blank
    return comment, code, plain


def assemble(text: str, spans: list[Span], lang: Language):
    """Join the spans into the comment, code and plain texts of a file."""
    comment_parts: list[str] = []
    code_parts: list[str] | None = [] if lang.code else None
    plain_parts: list[str] = []
    code_raw = lang.code and lang.code_by_default()
    plain_raw = not lang.code
    blank_text = blank(text)
    prev = 0
    for span in spans:
        gap = text[prev:span.start]
        blank_gap = blank_text[prev:span.start]
        comment_parts.append(blank_gap)
        if code_parts is not None:
            code_parts.append(gap if code_raw else blank_gap)
        plain_parts.append(gap if plain_raw else blank_gap)
        comment, code, plain = span_pieces(span, text, blank_text, lang.code)
        comment_parts.append(comment)
        if code_parts is not None:
            code_parts.append(code)
        plain_parts.append(plain)
        prev = span.end
    gap = text[prev:]
    blank_gap = blank_text[prev:]
    comment_parts.append(blank_gap)
    if code_parts is not None:
        code_parts.append(gap if code_raw else blank_gap)
    plain_parts.append(gap if plain_raw else blank_gap)
    comment = strip_comment_marks("".join(comment_parts))
    code = "".join(code_parts) if code_parts is not None else None
    plain = "".join(plain_parts)
    return comment, code, plain


def generic(text: str, lang: Language) -> Places:
    """Split a file the common way: scan for comments and strings, then join."""
    spans = scan(text, lang, 0, len(text), shebang_end(text))
    comment, code, plain = assemble(text, spans, lang)
    return Places(comment, code, plain, text, lang)


def shebang_end(text: str) -> int:
    """The index after the first line when it is a shebang, else 0."""
    if not text.startswith("#!"):
        return 0
    end = text.find("\n")
    return len(text) if end == -1 else end + 1


def span_at(text: str, lang: Language, index: int, end: int):
    """The span starting at `index`: a comment, a string, or None for plain text."""
    block = block_at(text, lang, index, end)
    if block is not None:
        marker, close = block
        close_at = text.find(close, index + len(marker), end)
        if close_at == -1:
            raise CannotTakeApart(line_of(text, index), "a closed comment",
                                  f"close the {marker!r} comment")
        return (Span("comment", index, close_at + len(close),
                     index + len(marker), close_at), close_at + len(close))
    marker = line_at(text, lang, index, end)
    if marker is not None:
        line_end = text.find("\n", index, end)
        line_end = end if line_end == -1 else line_end
        return (Span("comment", index, line_end, index + len(marker), line_end), line_end)
    opener = quote_at(text, lang, index, end)
    if opener is not None:
        close_at = find_close(text, index + len(opener), end, opener, lang)
        if close_at == -1:
            raise CannotTakeApart(line_of(text, index), "a closed quote",
                                  f"close the {opener!r} string")
        span = None
        if lang.code:
            span = Span("string", index, close_at + len(opener),
                        index + len(opener), close_at)
        return span, close_at + len(opener)
    return None


def scan(text: str, lang: Language, start: int, end: int, skip_until: int) -> list[Span]:
    """Every comment, string and here-document span in one range, in order."""
    spans: list[Span] = []
    if skip_until > start:
        spans.append(Span("none", start, min(skip_until, end)))
        start = min(skip_until, end)
    pattern = candidate_regex(lang)
    index = start
    while index < end:
        found = pattern.search(text, index, end)
        if found is None:
            break
        index = found.start()
        if text.startswith("<<", index):
            after = lang.heredoc(text, index, end, spans)
            if after is not None:
                index = after
                continue
        found_span = span_at(text, lang, index, end)
        if found_span is None:
            index += 1
            continue
        span, index = found_span
        if span is not None:
            spans.append(span)
    return spans


@lru_cache(maxsize=None)
def candidate_regex(lang: Language) -> re.Pattern[str]:
    """One pattern that finds the next mark of a language, in the order of its marks."""
    markers = lang.markers()
    if not markers:
        return re.compile(r"[^\s\S]")
    return re.compile("|".join(re.escape(marker) for marker in markers))


@lru_cache(maxsize=None)
def string_openers(lang: Language) -> tuple[str, ...]:
    """The string openers of a language, longest first, so a triple quote wins."""
    return tuple(sorted(lang.strings, key=len, reverse=True))


def block_at(text: str, lang: Language, index: int, end: int):
    """The block comment marker and its close at `index`, or None."""
    for marker, close in lang.block:
        if text.startswith(marker, index) and index + len(marker) <= end:
            return marker, close
    return None


def line_at(text: str, lang: Language, index: int, end: int):
    """The line comment marker at `index`, when what precedes it allows it."""
    for marker in lang.line:
        if not text.startswith(marker, index) or index + len(marker) > end:
            continue
        if marker in ("#", ";"):
            previous = text[index - 1] if index > 0 else "\n"
            if previous not in lang.before_comment():
                continue
        return marker
    return None


def quote_at(text: str, lang: Language, index: int, end: int):
    """The string opener at `index`, when quotes are skipped and may start here."""
    if not lang.quote_skip:
        return None
    for opener in string_openers(lang):
        if not text.startswith(opener, index) or index + len(opener) > end:
            continue
        if not lang.code and not quote_allowed(text, index):
            continue
        return opener
    return None


def quote_allowed(text: str, index: int) -> bool:
    """Whether a quote at `index` may open a string in a file without code."""
    return index == 0 or text[index - 1] in " \t\r\n:=,([{-"


def find_close(text: str, start: int, end: int, opener: str, lang: Language) -> int:
    """The index of the closing quote of a string, or -1 when it never closes."""
    index = start
    literal = lang.literal(opener)
    doubled = lang.doubled(opener)
    while index < end:
        if doubled and text.startswith(opener * 2, index):
            index += len(opener) * 2
            continue
        if text.startswith(opener, index):
            return index
        if not literal and not doubled and text[index] == "\\":
            index += 2
            continue
        index += 1
    return -1
