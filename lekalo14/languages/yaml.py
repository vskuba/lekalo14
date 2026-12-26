"""YAML: `#` comments, a doubled single quote keeps the quote inside a string."""
from __future__ import annotations

from .base import Language


class YamlLanguage(Language):
    """YAML doubles a single quote to keep it inside a string."""

    def doubled(self, opener: str) -> bool:
        """YAML keeps a single quote inside a string by writing it twice."""
        return opener == "'"


LANGUAGE = YamlLanguage(name="yaml", code=False, line=("#",),
                        extensions=(".yaml", ".yml"))
