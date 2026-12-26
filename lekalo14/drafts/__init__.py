"""The draft pipe: one step per file, in one list, over one draft.

Search: infer required lines, draft pattern lines
Documentation: lekalo14_propose
"""
from __future__ import annotations

from pathlib import Path

from . import depth, excepts, generated, groups, names, prefix, rest
from .base import Draft

STEPS = (generated.step, groups.step, rest.step, names.step, depth.step, prefix.step,
         excepts.step)


def propose_model(root, paths, all_paths=None):
    """The patterns with their required lines.

    Search: infer required lines, draft pattern lines
    """
    root = Path(root)
    paths = sorted(paths)
    all_paths = sorted(all_paths) if all_paths is not None else list(paths)
    draft = Draft(root=root, paths=paths, all_paths=all_paths)
    for step in STEPS:
        draft = step(draft)
    return draft.patterns
