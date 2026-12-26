"""JSON: no comments, no code, the whole file is text."""
from __future__ import annotations

from .base import Language
from .parts import Places


class JsonLanguage(Language):
    """JSON is all text: no code, no comments."""

    def take_apart(self, text: str) -> Places:
        """The whole file is text."""
        return Places("", None, text, text, self)


LANGUAGE = JsonLanguage(name="json", code=False, quote_skip=False,
                        extensions=(".json",))
