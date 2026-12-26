"""The language strategy: one row of the table and the ways it may differ.

The default answer of every way is the common one; a language that differs
overrides only its own way, and a language that only differs in data is a
plain `Language` with no class of its own.
"""
from __future__ import annotations

from dataclasses import dataclass

from .parts import Places, Span, generic


@dataclass(frozen=True)
class Language:
    """One row of the extension table: comments, quotes and whether there is code."""

    name: str
    code: bool = True
    line: tuple[str, ...] = ()
    block: tuple[tuple[str, str], ...] = ()
    strings: tuple[str, ...] = ('"', "'")
    quote_skip: bool = True
    extensions: tuple[str, ...] = ()
    shebangs: tuple[str, ...] = ()
    names: tuple[str, ...] = ()

    def take_apart(self, text: str) -> Places:
        """Split one file into the four places, or raise CannotTakeApart at its line."""
        return generic(text, self)

    def markers(self) -> tuple[str, ...]:
        """Every text that can start a comment or a string, in the order to try them."""
        markers: list[str] = [marker for marker, _ in self.block]
        markers.extend(self.line)
        if self.quote_skip:
            markers.extend(self.strings)
        return tuple(markers)

    def heredoc(self, text: str, index: int, end: int, spans: list[Span]) -> int | None:
        """The index after a here-document at `index`, or None when there is none."""
        return None

    def before_comment(self) -> str:
        """Characters that may stand right before a `#` or `;` comment mark."""
        return " \t\r\n"

    def literal(self, opener: str) -> bool:
        """Whether a string opened by `opener` has no escapes inside it."""
        return False

    def doubled(self, opener: str) -> bool:
        """Whether a string opened by `opener` keeps the quote by writing it twice."""
        return False

    def code_by_default(self) -> bool:
        """Whether the code place takes the text between the spans as raw code."""
        return True

    def runs(self, program: str) -> bool:
        """Whether a shebang naming `program` means this language."""
        return program in self.shebangs
