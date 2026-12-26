"""Dockerfiles: `#` comments, quoted strings."""
from __future__ import annotations

from .base import Language

LANGUAGE = Language(name="dockerfile", code=False, line=("#",),
                    names=("Dockerfile",), extensions=(".dockerfile",))
