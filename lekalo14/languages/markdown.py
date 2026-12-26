"""Markdown: HTML comments, the rest of the file is text."""
from __future__ import annotations

from .base import Language

LANGUAGE = Language(name="markdown", code=False, block=(("<!--", "-->"),),
                    quote_skip=False, extensions=(".md", ".markdown"))
