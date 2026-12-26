"""The rules of the lock: one file says how one part of the description can become softer.

A new part of the format is a new file here with GUARDS that names it, and one word in RULES. A test compares GUARDS
with the format: a part nobody guards could be weakened in silence.
"""
from __future__ import annotations

from . import (code_file, debt, demand, design, empty_pattern, except_path, exception,
               files_path, ignore, pattern, project)
from .base import Change, Loss

RULES = (demand, pattern, files_path, except_path, empty_pattern, code_file, exception,
         debt, ignore, project, design)


def find_losses(change: Change) -> list[Loss]:
    """Everything the present description demands less than the base."""
    return [one for rule in RULES for one in rule.loss(change)]
