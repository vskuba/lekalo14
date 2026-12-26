"""TOML: `#` comments, triple-quoted strings have no escapes."""
from __future__ import annotations

from .base import Language


class TomlLanguage(Language):
    """TOML triple-quoted strings have no escapes."""

    def literal(self, opener: str) -> bool:
        """A triple-quoted TOML string has no escapes."""
        return opener == "'''"


LANGUAGE = TomlLanguage(name="toml", code=False, line=("#",),
                        strings=('"""', "'''", '"', "'"), extensions=(".toml",))
