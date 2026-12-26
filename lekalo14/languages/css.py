"""CSS: block comments, quoted strings."""
from __future__ import annotations

from .base import Language

LANGUAGE = Language(name="css", block=(("/*", "*/"),), strings=('"', "'"),
                    extensions=(".css",))
