"""INI and config files: `#` and `;` comments, quoted strings."""
from __future__ import annotations

from .base import Language

LANGUAGE = Language(name="ini", code=False, line=("#", ";"),
                    extensions=(".ini", ".cfg", ".conf"))
