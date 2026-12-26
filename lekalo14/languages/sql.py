"""SQL: line and block comments, a doubled quote keeps the quote inside a string."""
from __future__ import annotations

from .base import Language


class SqlLanguage(Language):
    """SQL doubles a quote to keep it inside a string."""

    def doubled(self, opener: str) -> bool:
        """SQL keeps a quote inside a string by writing it twice."""
        return True


LANGUAGE = SqlLanguage(name="sql", line=("--",), block=(("/*", "*/"),),
                       strings=('"', "'"), extensions=(".sql",))
