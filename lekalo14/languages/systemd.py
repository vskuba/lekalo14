"""Systemd units: `#` and `;` comments, quoted strings."""
from __future__ import annotations

from .base import Language

LANGUAGE = Language(name="systemd", code=False, line=("#", ";"), extensions=(
    ".service", ".socket", ".timer", ".target", ".mount", ".path", ".slice",
    ".scope", ".device", ".swap", ".automount"))
