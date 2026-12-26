"""JavaScript and TypeScript: line and block comments, quoted strings."""
from __future__ import annotations

from .base import Language

LANGUAGE = Language(name="javascript", line=("//",),
                    block=(("/**", "*/"), ("/*", "*/")), strings=('"', "'", "`"),
                    extensions=(".js", ".mjs", ".cjs", ".jsx", ".ts", ".mts",
                                ".cts", ".tsx"), shebangs=("node",))
