"""Check that the package obeys its own patterns, from any folder."""

from pathlib import Path

from lekalo14 import lekalo14_check


def test_lekalo14():
    """Assert the package passes its own patterns, so a broken pattern fails here."""
    assert lekalo14_check(Path(__file__).parents[1]) == []


if __name__ == "__main__":
    test_lekalo14()
