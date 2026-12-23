"""tests/formats/<N>: frozen projects, expected errors by file, line and rule."""
from pathlib import Path

from lekalo14 import lekalo14_report

ROOT = Path(__file__).resolve().parent / "formats" / "1" / "project"


def test_format_1_frozen_project():
    """The format 1 sample gives exactly its expected errors."""
    faults = lekalo14_report(ROOT)
    assert [(f.file, f.line, f.name) for f in faults] == [
        ("tools/db_/db_read.py", 1, "Search: *"),
    ]
