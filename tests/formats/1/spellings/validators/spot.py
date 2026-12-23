"""Spot the bad word."""

BAD = "BAD"


def spot(file):
    """Spot the bad word."""
    return "no BAD word" if "BAD" in file.anywhere else True
