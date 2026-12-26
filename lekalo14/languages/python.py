"""Python: the token stream splits the file, docstrings are comments.

A string that starts a module, class or function body is a docstring and
belongs to comment; every other string's words belong to text, and the
expression inside an f-string belongs to code.
"""
from __future__ import annotations

import ast
import io
import tokenize

from .base import Language
from .parts import CannotTakeApart, Places, Span, assemble, shebang_end

_COMMENT = tokenize.COMMENT
_STRING = tokenize.STRING
_FSTRING_START = getattr(tokenize, "FSTRING_START", -1)
_FSTRING_MIDDLE = getattr(tokenize, "FSTRING_MIDDLE", -1)
_FSTRING_END = getattr(tokenize, "FSTRING_END", -1)


class PythonLanguage(Language):
    """Python, read by the token stream, not by the common scan."""

    def take_apart(self, text: str) -> Places:
        """Split a Python file: docstrings are comment, strings are text."""
        return _python(text, self)

    def runs(self, program: str) -> bool:
        """Any program whose name starts with `python` is Python."""
        return program in self.shebangs or program.startswith("python")


LANGUAGE = PythonLanguage(name="python", extensions=(".py",), shebangs=("python",))


def _python(text: str, lang: Language) -> Places:
    """Split a Python file by its tokens, docstrings into comment."""
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        raise CannotTakeApart(exc.lineno or 1, "Python that parses",
                              f"fix the syntax ({exc.msg})") from None
    docs = _docstring_starts(tree)
    spans: list[Span] = []
    if text.startswith("#!"):
        spans.append(Span("none", 0, shebang_end(text)))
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
    comment, code, plain = assemble(text, spans, lang)
    return Places(comment, code, plain, text, lang)


def _python_span(token, starts: list[int], text: str, docs: set[tuple[int, int]]):
    """The span of one token: a comment, a string, or None for plain code."""
    kind = token.type
    if kind not in (_COMMENT, _STRING, _FSTRING_START, _FSTRING_MIDDLE, _FSTRING_END):
        return None
    start = starts[token.start[0] - 1] + token.start[1]
    end = starts[token.end[0] - 1] + token.end[1]
    if kind == _COMMENT:
        first = token.start[0] == 1 and text.startswith("#!")
        return None if first else Span("comment", start, end, start + 1, end)
    if kind != _STRING:  # of an f-string only the middle is words
        return Span("string", start, end, end if kind == _FSTRING_START else start,
                    start if kind == _FSTRING_END else end)
    if _FSTRING_START == -1:
        fstring = _python_fstring_spans(text, start, end)
        if fstring is not None:
            return fstring
    quote_start = _python_quote_start(text, start, end)
    quote_end = _python_quote_end(text, start, end)
    if quote_start is None or quote_end is None:
        return None
    return Span("comment" if token.start in docs else "string", start, end, quote_start, quote_end)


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


def _docstring_starts(tree) -> set[tuple[int, int]]:
    """The start of every docstring: the first statement of a body that is a string."""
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
    """The statement children of a node: bodies, handlers and cases."""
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
    """The index after the opening quote of a string token, or None."""
    index = start
    while index < end and text[index] not in "\"'":
        index += 1
    if index >= end:
        return None
    if text.startswith('"""', index) or text.startswith("'''", index):
        return index + 3
    return index + 1


def _python_quote_end(text: str, start: int, end: int):
    """The index before the closing quote of a string token, or None."""
    if text.endswith('"""', start, end) or text.endswith("'''", start, end):
        return end - 3
    if end > start and text[end - 1] in "\"'":
        return end - 1
    return None


def _token_line(exc: BaseException) -> int:
    """The line of a tokenize error, or 1 when the error does not name one."""
    if isinstance(exc, tokenize.TokenError):
        where = exc.args[1] if len(exc.args) > 1 else (1, 0)
        return where[0] if isinstance(where, tuple) else 1
    return getattr(exc, "lineno", 1) or 1
