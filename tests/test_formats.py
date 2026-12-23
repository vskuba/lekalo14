"""tests/formats/<N>: frozen projects, expected errors by file, line and rule."""
from pathlib import Path

from lekalo14 import lekalo14_report
from lekalo14.config import config_read

ROOT = Path(__file__).resolve().parent / "formats" / "1" / "project"


def test_format_1_frozen_project():
    """The format 1 sample gives exactly its expected errors."""
    faults = lekalo14_report(ROOT)
    assert [(f.file, f.line, f.name) for f in faults] == [
        ("tools/db_/db_read.py", 1, "Search: *"),
    ]


def test_format_1_every_correct_spelling_is_accepted(tmp_path):
    """A new check of the YAML must never blame a value that was correct before."""
    folder = tmp_path / ".lekalo14"
    folder.mkdir()
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(
        (ROOT.parent / "spellings" / "patterns.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    config, errors = config_read(tmp_path)
    assert [str(fault) for fault in errors] == []
    assert config.patterns["one_word_list"]["uses"] == ["one_word_list"]
    assert "http://example.org/a:b" in config.patterns["long_lists"]["why"]
