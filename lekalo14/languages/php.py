"""PHP: code only inside `<?php` and `<?=`, the rest of the file is text.

A here-document is text, and a `?>` inside a comment, string or here-document
does not end the PHP block.
"""
from __future__ import annotations

import re
from functools import lru_cache

from .base import Language
from .parts import Places, Span, assemble, scan, shebang_end, span_at


class PhpLanguage(Language):
    """PHP, read by its tags, the common scan inside them only."""

    def take_apart(self, text: str) -> Places:
        """Split a PHP file: code inside the tags, text outside them."""
        return _php(text, self)

    def markers(self) -> tuple[str, ...]:
        """The common marks plus the here-document open of PHP."""
        return (*super().markers(), "<<<")

    def heredoc(self, text: str, index: int, end: int, spans: list[Span]) -> int | None:
        """The index after a here-document at `index`; PHP always continues after it."""
        return _heredoc(text, index, end, spans)

    def before_comment(self) -> str:
        """`#` may follow a separator as well as a space."""
        return " \t\r\n;|&()"

    def code_by_default(self) -> bool:
        """The code place takes only the spans inside the tags, not the gaps."""
        return False


LANGUAGE = PhpLanguage(name="php", line=("//", "#"),
                       block=(("/**", "*/"), ("/*", "*/")), strings=('"', "'"),
                       extensions=(".php",), shebangs=("php",))


def _php(text: str, lang: Language) -> Places:
    """Split a PHP file: text outside the tags, the common scan inside them."""
    pos = shebang_end(text)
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
        inner = scan(text, lang, code_start, close_at, 0)
        spans.extend(_with_code_region(code_start, close_at, inner))
        if tag_end == -1:
            pos = len(text)
        else:
            spans.append(Span("none", tag_end, tag_end + 2))
            pos = tag_end + 2
    comment, code, plain = assemble(text, spans, lang)
    return Places(comment, code, plain, text, lang)


def _with_code_region(start: int, end: int, spans: list[Span]) -> list[Span]:
    """Fill the gaps of one PHP block with code spans."""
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
    """The first `<?php` or `<?=` at or after `start`, or None."""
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
            index = lang.heredoc(text, index, end, [])
            continue
        found_span = span_at(text, lang, index, end)
        if found_span is None:
            index += 1
            continue
        _, index = found_span
    return -1


@lru_cache(maxsize=None)
def _php_close_regex(lang: Language) -> re.Pattern[str]:
    """One pattern that finds the next `?>` or mark of a PHP block."""
    markers = ("?>", *lang.markers())
    return re.compile("|".join(re.escape(marker) for marker in markers))


def _heredoc(text: str, index: int, end: int, spans: list[Span]) -> int:
    """A here-document is text; return the index after it."""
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
