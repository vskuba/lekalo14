"""A file no language claims: no code, no comments, the whole file is text."""
from __future__ import annotations

from .base import Language
from .parts import Places


class UnknownLanguage(Language):
    """An unknown file is all text: no code, no comments."""

    def take_apart(self, text: str) -> Places:
        """The whole file is text."""
        return Places("", None, text, text, self)


LANGUAGE = UnknownLanguage(name="unknown", code=False, quote_skip=False)
