"""Shell: `#` comments, single quotes are literal, here-documents are text."""
from __future__ import annotations

import re

from .base import Language
from .parts import Span

_HEREDOC_LABEL = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


class ShellLanguage(Language):
    """Shell: single quotes are literal, a here-document is text."""

    def markers(self) -> tuple[str, ...]:
        """The common marks plus the here-document open of shell."""
        return (*super().markers(), "<<")

    def heredoc(self, text: str, index: int, end: int, spans: list[Span]) -> int | None:
        """The index after a shell here-document, or None when it is not one."""
        return _shell_heredoc(text, index, end, spans)

    def before_comment(self) -> str:
        """`#` may follow a separator as well as a space."""
        return " \t\r\n;|&()"

    def literal(self, opener: str) -> bool:
        """A single-quoted shell string has no escapes."""
        return opener == "'"


LANGUAGE = ShellLanguage(name="shell", line=("#",), strings=('"', "'"),
                         extensions=(".sh", ".bash", ".zsh"),
                         shebangs=("sh", "bash", "zsh"))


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
