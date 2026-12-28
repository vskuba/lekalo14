"""Filter 3: design patterns, only while there are no errors."""
from __future__ import annotations

from ..design import read_designs
from .base import Reading


def step(reading: Reading) -> Reading:
    """Read the design patterns, only while there are no errors."""
    if not reading.errors:
        reading.config.designs = read_designs(reading.raw.get("designs", ()),
                                              reading.config.patterns, reading.errors)
    return reading

