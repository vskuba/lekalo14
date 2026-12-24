"""One table of languages and one small scanner for the four places."""
from __future__ import annotations

import ast
import io
import re
import tokenize
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

_HEREDOC_LABEL = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_COMMENT = tokenize.COMMENT
_STRING = tokenize.STRING
_FSTRING_START = getattr(tokenize, "FSTRING_START", -1)
_FSTRING_MIDDLE = getattr(tokenize, "FSTRING_MIDDLE", -1)
_FSTRING_END = getattr(tokenize, "FSTRING_END", -1)


class CannotTakeApart(Exception):
    """A file cannot be split into places, with the line that stops it."""

    def __init__(self, line: int, expected: str, fix: str):
        super().__init__(expected)
        self.line = line
        self.expected = expected
        self.fix = fix


@dataclass(frozen=True)
class Language:
    """One row of the extension table: comments, quotes and whether there is code."""

    name: str
    code: bool = True
    line: tuple[str, ...] = ()
    block: tuple[tuple[str, str], ...] = ()
    strings: tuple[str, ...] = ('"', "'")
    quote_skip: bool = True
    php: bool = False
    json: bool = False
    extensions: tuple[str, ...] = ()
    shebangs: tuple[str, ...] = ()
    names: tuple[str, ...] = ()


def _lang(name, **kwargs):
    return Language(name=name, **kwargs)


PYTHON = _lang("python", extensions=(".py",), shebangs=("python",))
PHP = _lang("php", line=("//", "#"), block=(("/**", "*/"), ("/*", "*/")),
            strings=('"', "'"), php=True, extensions=(".php",), shebangs=("php",))
JS = _lang("javascript", line=("//",), block=(("/**", "*/"), ("/*", "*/")),
           strings=('"', "'", "`"), extensions=(
               ".js", ".mjs", ".cjs", ".jsx", ".ts", ".mts", ".cts", ".tsx"),
           shebangs=("node",))
CSS = _lang("css", block=(("/*", "*/"),), strings=('"', "'"), extensions=(".css",))
SHELL = _lang("shell", line=("#",), strings=('"', "'"), extensions=(".sh", ".bash", ".zsh"),
              shebangs=("sh", "bash", "zsh"))
SQL = _lang("sql", line=("--",), block=(("/*", "*/"),), strings=('"', "'"),
            extensions=(".sql",))
YAML = _lang("yaml", code=False, line=("#",), extensions=(".yaml", ".yml"))
TOML = _lang("toml", code=False, line=("#",), strings=('"""', "'''", '"', "'"),
             extensions=(".toml",))
INI = _lang("ini", code=False, line=("#", ";"), extensions=(".ini", ".cfg", ".conf"))
ENV = _lang("env", code=False, line=("#",), extensions=(".env",), names=(".env",))
SYSTEMD = _lang("systemd", code=False, line=("#", ";"), extensions=(
    ".service", ".socket", ".timer", ".target", ".mount", ".path", ".slice",
    ".scope", ".device", ".swap", ".automount"))
DOCKER = _lang("dockerfile", code=False, line=("#",), names=("Dockerfile",),
               extensions=(".dockerfile",))
MARKDOWN = _lang("markdown", code=False, block=(("<!--", "-->"),), quote_skip=False,
                 extensions=(".md", ".markdown"))
HTML = _lang("html", code=False, block=(("<!--", "-->"),), quote_skip=False,
             extensions=(".html", ".htm"))
JSON = _lang("json", code=False, json=True, quote_skip=False, extensions=(".json",))
UNKNOWN = _lang("unknown", code=False, quote_skip=False)

TABLE = (PYTHON, PHP, JS, CSS, SHELL, SQL, YAML, TOML, INI, ENV, SYSTEMD,
         DOCKER, MARKDOWN, HTML, JSON)


def language_of(path: str | Path, text: str) -> Language:
    """The row for a path, or for the first line's `#!` when there is no extension."""
    name = Path(path).name
    for lang in TABLE:
        if name in lang.names:
            return lang
    suffix = Path(path).suffix.lower()
    if suffix:
        for lang in TABLE:
            if suffix in lang.extensions:
                return lang
        return UNKNOWN
    first = text.splitlines()[0] if text.splitlines() else ""
    if first.startswith("#!"):
        words = first[2:].split()
        for word in words:
            base = Path(word).name
            for lang in TABLE:
                if base in lang.shebangs or (lang is PYTHON and base.startswith("python")):
                    return lang
    return UNKNOWN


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


def take_apart(path: str | Path, text: str) -> Places:
    """Split one file into the four places, or raise CannotTakeApart at its line."""
    lang = language_of(path, text)
    if lang is JSON or lang is UNKNOWN:
        return Places("", None, text, text, lang)
    if lang is PYTHON:
        return _python(text)
    if lang.php:
        return _php(text, lang)
    return _generic(text, lang)


def _blank(value: str) -> str:
    parts = []
    for line in value.splitlines(keepends=True):
        if line.endswith("\r\n"):
            parts.append(" " * (len(line) - 2) + "\r\n")
        elif line.endswith(("\n", "\r")):
            parts.append(" " * (len(line) - 1) + line[-1])
        else:
            parts.append(" " * len(line))
    return "".join(parts)


def _line_of(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


def _strip_comment_marks(value: str) -> str:
    if "*" not in value:
        return value
    lines = []
    for line in value.split("\n"):
        stripped = line.lstrip()
        if stripped.startswith("*") and (len(stripped) == 1 or stripped[1].isspace()):
            line = line[:len(line) - len(stripped)] + stripped[1:]
        lines.append(line)
    return "\n".join(lines)


def _span_pieces(span: Span, text: str, blank_text: str, has_code: bool):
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


def _assemble(text: str, spans: list[Span], lang: Language):
    comment_parts: list[str] = []
    code_parts: list[str] | None = [] if lang.code else None
    plain_parts: list[str] = []
    code_raw = lang.code and not lang.php
    plain_raw = not lang.code
    blank_text = _blank(text)
    prev = 0
    for span in spans:
        gap = text[prev:span.start]
        blank_gap = blank_text[prev:span.start]
        comment_parts.append(blank_gap)
        if code_parts is not None:
            code_parts.append(gap if code_raw else blank_gap)
        plain_parts.append(gap if plain_raw else blank_gap)
        comment, code, plain = _span_pieces(span, text, blank_text, lang.code)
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
    comment = _strip_comment_marks("".join(comment_parts))
    code = "".join(code_parts) if code_parts is not None else None
    plain = "".join(plain_parts)
    return comment, code, plain


def _generic(text: str, lang: Language) -> Places:
    spans = _scan(text, lang, 0, len(text), _shebang_end(text))
    comment, code, plain = _assemble(text, spans, lang)
    return Places(comment, code, plain, text, lang)


def _php(text: str, lang: Language) -> Places:
    pos = _shebang_end(text)
    spans: list[Span] = []
    if pos:
        spans.append(Span("none", 0, pos))
    while pos < len(text):
        open_at = _php_open(text, pos)
        if open_at is None:
            spans.append(Span("text", pos, len(text)))
            break
        if open_at > pos:
            spans.append(Span("text", pos, open_at))
        tag_end = _php_close(text, lang, open_at + 2)
        close_at = len(text) if tag_end == -1 else tag_end
        tag = "<?=" if text.startswith("<?=", open_at) else "<?php"
        spans.append(Span("none", open_at, open_at + len(tag)))
        code_start = open_at + len(tag)
        inner = _scan(text, lang, code_start, close_at, 0)
        spans.extend(_with_code_region(code_start, close_at, inner))
        if tag_end == -1:
            pos = len(text)
        else:
            spans.append(Span("none", tag_end, tag_end + 2))
            pos = tag_end + 2
    comment, code, plain = _assemble(text, spans, lang)
    return Places(comment, code, plain, text, lang)


def _with_code_region(start: int, end: int, spans: list[Span]) -> list[Span]:
    out: list[Span] = []
    cursor = start
    for span in spans:
        if span.start > cursor:
            out.append(Span("code", cursor, span.start))
        out.append(span)
        cursor = max(cursor, span.end)
    if cursor < end:
        out.append(Span("code", cursor, end))
    return out


def _php_open(text: str, start: int):
    candidates = [index for index in (text.find("<?php", start), text.find("<?=", start))
                  if index != -1]
    return min(candidates) if candidates else None



def _php_close(text: str, lang: Language, start: int) -> int:
    """The first `?>` outside a PHP comment, string or here-document, or -1."""
    index = start
    end = len(text)
    pattern = _php_close_regex(lang)
    while index < end:
        found = pattern.search(text, index, end)
        if found is None:
            break
        index = found.start()
        if text.startswith("?>", index):
            return index
        if text.startswith("<<<", index):
            index = _heredoc(text, index, end, [])
            continue
        found_span = _span_at(text, lang, index, end)
        if found_span is None:
            index += 1
            continue
        _, index = found_span
    return -1


def _shell_heredoc(text: str, index: int, end: int, spans: list[Span]):
    """A shell here-document is text; return the index after it, or None when it is not one."""
    line_end = text.find("\n", index, end)
    line_end = end if line_end == -1 else line_end
    head = text[index + 2:line_end]
    tabs = head.startswith("-")
    if tabs:
        head = head[1:]
    head = head.strip()
    if not head or head.startswith("<"):
        return None
    label = head.strip("'\"")
    if not _HEREDOC_LABEL.fullmatch(label):
        return None
    pos = line_end + 1
    while pos <= end:
        next_end = text.find("\n", pos, end)
        next_end = end if next_end == -1 else next_end
        line = text[pos:next_end]
        if (line.lstrip("\t") if tabs else line) == label:
            spans.append(Span("text", index, next_end))
            return next_end
        if next_end == end:
            break
        pos = next_end + 1
    return None


def _shebang_end(text: str) -> int:
    if not text.startswith("#!"):
        return 0
    end = text.find("\n")
    return len(text) if end == -1 else end + 1


def _span_at(text: str, lang: Language, index: int, end: int):
    block = _block_at(text, lang, index, end)
    if block is not None:
        marker, close = block
        close_at = text.find(close, index + len(marker), end)
        if close_at == -1:
            raise CannotTakeApart(_line_of(text, index), "a closed comment",
                                  f"close the {marker!r} comment")
        return (Span("comment", index, close_at + len(close),
                     index + len(marker), close_at), close_at + len(close))
    marker = _line_at(text, lang, index, end)
    if marker is not None:
        line_end = text.find("\n", index, end)
        line_end = end if line_end == -1 else line_end
        return (Span("comment", index, line_end, index + len(marker), line_end), line_end)
    quote = _quote_at(text, lang, index, end)
    if quote is not None:
        opener, closer = quote
        close_at = _find_close(text, index + len(opener), closer, end, opener, lang)
        if close_at == -1:
            raise CannotTakeApart(_line_of(text, index), "a closed quote",
                                  f"close the {opener!r} string")
        span = None
        if lang.code:
            span = Span("string", index, close_at + len(closer),
                        index + len(opener), close_at)
        return span, close_at + len(closer)
    return None


def _scan(text: str, lang: Language, start: int, end: int, skip_until: int) -> list[Span]:
    spans: list[Span] = []
    if skip_until > start:
        spans.append(Span("none", start, min(skip_until, end)))
        start = min(skip_until, end)
    pattern = _candidate_regex(lang)
    index = start
    while index < end:
        found = pattern.search(text, index, end)
        if found is None:
            break
        index = found.start()
        if lang.code and lang.php and text.startswith("<<<", index):
            index = _heredoc(text, index, end, spans)
            continue
        if lang is SHELL and text.startswith("<<", index) and not text.startswith("<<<", index):
            after = _shell_heredoc(text, index, end, spans)
            if after is not None:
                index = after
                continue
        found_span = _span_at(text, lang, index, end)
        if found_span is None:
            index += 1
            continue
        span, index = found_span
        if span is not None:
            spans.append(span)
    return spans


@lru_cache(maxsize=None)
def _markers(lang: Language) -> tuple[str, ...]:
    markers: list[str] = [marker for marker, _ in lang.block]
    markers.extend(lang.line)
    if lang.quote_skip:
        markers.extend(lang.strings)
    if lang.code and lang.php:
        markers.append("<<<")
    if lang is SHELL:
        markers.append("<<")
    return tuple(markers)


@lru_cache(maxsize=None)
def _candidate_regex(lang: Language) -> re.Pattern[str]:
    markers = _markers(lang)
    if not markers:
        return re.compile(r"[^\s\S]")
    return re.compile("|".join(re.escape(marker) for marker in markers))


@lru_cache(maxsize=None)
def _php_close_regex(lang: Language) -> re.Pattern[str]:
    markers = ("?>", *_markers(lang))
    return re.compile("|".join(re.escape(marker) for marker in markers))


@lru_cache(maxsize=None)
def _string_openers(lang: Language) -> tuple[str, ...]:
    return tuple(sorted(lang.strings, key=len, reverse=True))


def _block_at(text: str, lang: Language, index: int, end: int):
    for marker, close in lang.block:
        if text.startswith(marker, index) and index + len(marker) <= end:
            return marker, close
    return None


def _line_at(text: str, lang: Language, index: int, end: int):
    for marker in lang.line:
        if not text.startswith(marker, index) or index + len(marker) > end:
            continue
        if marker in ("#", ";"):
            previous = text[index - 1] if index > 0 else "\n"
            allowed = " \t\r\n"
            if lang is SHELL or lang is PHP:
                allowed += ";|&()"
            if previous not in allowed:
                continue
        return marker
    return None


def _quote_at(text: str, lang: Language, index: int, end: int):
    if not lang.quote_skip:
        return None
    for opener in _string_openers(lang):
        if not text.startswith(opener, index) or index + len(opener) > end:
            continue
        if not lang.code and not _quote_allowed(text, index):
            continue
        closer = opener
        return opener, closer
    return None


def _quote_allowed(text: str, index: int) -> bool:
    if index == 0 or text[index - 1] in " \t\r\n:=,([{-":
        return True
    return False


def _find_close(text: str, start: int, closer: str, end: int, opener: str,
                lang: Language) -> int:
    index = start
    literal = (lang is SHELL and opener == "'") or (lang is TOML and opener == "\'\'\'")
    doubled = lang is SQL or (lang is YAML and opener == "'")
    while index < end:
        if doubled and text.startswith(closer + closer, index):
            index += len(closer) * 2
            continue
        if text.startswith(closer, index):
            return index
        if not literal and not doubled and text[index] == "\\":
            index += 2
            continue
        index += 1
    return -1


def _heredoc(text: str, index: int, end: int, spans: list[Span]) -> int:
    line_end = text.find("\n", index, end)
    if line_end == -1:
        return end
    head = text[index + 3:line_end].strip()
    head = head.strip("'\"")
    label = head.split()[0] if head.split() else ""
    if not label:
        return line_end + 1
    marker = label + ";"
    close_at = text.find(marker, line_end + 1, end)
    if close_at == -1:
        close_at = text.find("\n" + label, line_end + 1, end)
        if close_at != -1:
            close_at += 1
    if close_at == -1:
        return line_end + 1
    spans.append(Span("string", index, close_at + len(label), line_end + 1, close_at))
    return close_at + len(label)


def _python_span(token, starts: list[int], text: str, docs: set[tuple[int, int]]):
    kind = token.type
    if kind == _COMMENT:
        if token.start[0] == 1 and text.startswith("#!"):
            return None
        start = starts[token.start[0] - 1] + token.start[1]
        end = starts[token.end[0] - 1] + token.end[1]
        return Span("comment", start, end, start + 1, end)
    if kind in (_FSTRING_START, _FSTRING_MIDDLE, _FSTRING_END):
        start = starts[token.start[0] - 1] + token.start[1]
        end = starts[token.end[0] - 1] + token.end[1]
        if kind == _FSTRING_START:
            return Span("string", start, end, end, end)
        if kind == _FSTRING_MIDDLE:
            return Span("string", start, end, start, end)
        return Span("string", start, end, start, start)
    if kind == _STRING:
        start = starts[token.start[0] - 1] + token.start[1]
        end = starts[token.end[0] - 1] + token.end[1]
        if _FSTRING_START == -1:
            fstring = _python_fstring_spans(text, start, end)
            if fstring is not None:
                return fstring
        quote_start = _python_quote_start(text, start, end)
        quote_end = _python_quote_end(text, start, end)
        if quote_start is None or quote_end is None:
            return None
        doc = (token.start[0], token.start[1]) in docs
        return Span("comment" if doc else "string", start, end, quote_start, quote_end)
    return None


def _python_fstring_spans(text: str, start: int, end: int):
    """Split a pre-3.12 f-string token into its literal and expression spans."""
    raw = text[start:end]
    quote_at = 0
    while quote_at < len(raw) and raw[quote_at] in "rRbBuUfF":
        quote_at += 1
    prefix = raw[:quote_at].lower()
    if "f" not in prefix or quote_at >= len(raw) or raw[quote_at] not in "\"'":
        return None
    quote = raw[quote_at:quote_at + 3] \
        if raw[quote_at:quote_at + 3] in ('"""', "'''") else raw[quote_at]
    body_start = start + quote_at + len(quote)
    body_end = end - len(quote)
    if body_end < body_start:
        return None
    spans = [Span("string", start, body_start, body_start, body_start)]
    literal_start = body_start
    index = body_start
    while index < body_end:
        if text[index] == "{":
            if index + 1 < body_end and text[index + 1] == "{":
                index += 2
                continue
            if literal_start < index:
                spans.append(Span("string", literal_start, index, literal_start, index))
            close_at, format_at = _python_fstring_field(text, index + 1, body_end)
            if close_at is None:
                return None
            if format_at is not None and format_at + 1 < close_at:
                spans.append(Span("string", format_at + 1, close_at,
                                  format_at + 1, close_at))
            index = close_at + 1
            literal_start = index
            continue
        if text[index] == "}" and index + 1 < body_end and text[index + 1] == "}":
            index += 2
            continue
        index += 1
    if literal_start < body_end:
        spans.append(Span("string", literal_start, body_end, literal_start, body_end))
    spans.append(Span("string", body_end, end, body_end, body_end))
    return spans


def _python_fstring_field(text: str, index: int, end: int):
    """Find a pre-3.12 f-string field end and its top-level format colon."""
    depth = 1
    quote = None
    format_at = None
    while index < end:
        char = text[index]
        if quote is not None:
            if char == "\\":
                index += 2
                continue
            if text.startswith(quote, index):
                index += len(quote)
                quote = None
                continue
            index += 1
            continue
        if char in "\"'":
            quote = text[index:index + 3] \
                if text[index:index + 3] in ('"""', "'''") else char
            index += len(quote)
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return index, format_at
        elif char == ":" and depth == 1 and format_at is None:
            format_at = index
        index += 1
    return None, None


def _python(text: str) -> Places:
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        raise CannotTakeApart(exc.lineno or 1, "Python that parses",
                              f"fix the syntax ({exc.msg})") from None
    docs = _docstring_starts(tree)
    spans: list[Span] = []
    if text.startswith("#!"):
        spans.append(Span("none", 0, _shebang_end(text)))
    starts = _line_starts(text)
    try:
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            span = _python_span(token, starts, text, docs)
            if isinstance(span, list):
                spans.extend(span)
            elif span is not None:
                spans.append(span)
    except (tokenize.TokenError, IndentationError) as exc:
        line = _token_line(exc)
        raise CannotTakeApart(line, "Python that tokenizes",
                              f"fix the syntax ({type(exc).__name__})") from None
    comment, code, plain = _assemble(text, spans, PYTHON)
    return Places(comment, code, plain, text, PYTHON)


def _docstring_starts(tree) -> set[tuple[int, int]]:
    starts: set[tuple[int, int]] = set()
    pending = [tree]
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) \
                    and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                starts.add((body[0].value.lineno, body[0].value.col_offset))
        pending.extend(_statement_children(node))
    return starts


def _statement_children(node):
    for name in ("body", "orelse", "finalbody"):
        value = getattr(node, name, None)
        if isinstance(value, list):
            for item in value:
                if isinstance(item, ast.stmt):
                    yield item
    for name in ("handlers", "cases"):
        value = getattr(node, name, None)
        if isinstance(value, list):
            yield from value


def _line_starts(text: str) -> list[int]:
    """Where every line begins, as tokenize counts lines: only a new line ends one."""
    starts = [0]
    for line in text.split("\n"):
        starts.append(starts[-1] + len(line) + 1)
    return starts


def _python_quote_start(text: str, start: int, end: int):
    index = start
    while index < end and text[index] not in "\"'":
        index += 1
    if index >= end:
        return None
    if text.startswith('"""', index) or text.startswith("'''", index):
        return index + 3
    return index + 1


def _python_quote_end(text: str, start: int, end: int):
    index = end
    if text.endswith('"""', start, end) or text.endswith("'''", start, end):
        return end - 3
    if end > start and text[end - 1] in "\"'":
        return end - 1
    return None


def _token_line(exc: BaseException) -> int:
    if isinstance(exc, tokenize.TokenError):
        where = exc.args[1] if len(exc.args) > 1 else (1, 0)
        return where[0] if isinstance(where, tuple) else 1
    return getattr(exc, "lineno", 1) or 1
