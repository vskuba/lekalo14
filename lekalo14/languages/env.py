"""Environment files: `#` comments, quoted values."""
from __future__ import annotations

from .base import Language

LANGUAGE = Language(name="env", code=False, line=("#",), extensions=(".env",),
                    names=(".env",))
