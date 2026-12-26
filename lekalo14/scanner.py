"""One table of languages and one small scanner for the four places."""
from __future__ import annotations

from pathlib import Path

from .languages import LANGUAGES, UNKNOWN
from .languages.base import Language
from .languages.parts import CannotTakeApart, Places

TABLE = LANGUAGES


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
                if lang.runs(base):
                    return lang
    return UNKNOWN


def take_apart(path: str | Path, text: str) -> Places:
    """Split one file into the four places, or raise CannotTakeApart at its line."""
    return language_of(path, text).take_apart(text)
