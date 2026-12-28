"""Filter 5: a line must prove itself, unless an error already stops it."""
from __future__ import annotations

from pathlib import Path
from string import ascii_letters, digits

from ..gaps import GAP
from ..read import Error
from .base import NEWEST_FORMAT, Config, Reading


def step(reading: Reading) -> Reading:
    """Stop on another format, keep errors, otherwise prove every line."""
    if reading.config.format != NEWEST_FORMAT:
        reading.config = None
        reading.done = True
        return reading
    if reading.errors:
        reading.done = True
        return reading
    config, errors = _step2(reading.config, reading.root, reading.errors)
    reading.config = config
    reading.errors = errors
    return reading


def _prove(gap) -> bool:
    """The line accepts a made text, and refuses the same text without its fixed part."""
    made = next((sign for sign in ascii_letters + digits if sign not in gap.raw), "x")
    return gap.match(GAP.sub(made, gap.raw)) is not None and gap.match(made * len(GAP.findall(gap.raw))) is None


def _step2(config: Config, root: Path, errors: list[Error]):
    for name, pattern in config.patterns.items():
        if pattern.get("builtin"):
            continue
        for req in pattern["requirements"]:
            if not _prove(req["gap"]):
                errors.append(Error(pattern["file"], req["line"], name,
                                    "a line that proves itself",
                                    "make the line accept a made text and fail without it"))
    return config, errors
