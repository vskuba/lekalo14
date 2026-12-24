"""tests/formats/<N>: frozen projects, expected errors by file, line and rule."""
from pathlib import Path

from lekalo14 import lekalo14_report
from lekalo14.config import config_read

ROOT = Path(__file__).resolve().parent / "formats" / "1" / "project"


def test_format_1_frozen_project():
    """The format 1 sample gives exactly its expected errors."""
    errors = lekalo14_report(ROOT)
    assert [(f.file, f.line, f.name) for f in errors] == [
        ("tools/db_/db_read.py", 1, "Search: *"),
    ]


def test_format_1_php_file_is_judged_by_code():
    """The PHP sample is owned and checked by its code place."""
    errors = lekalo14_report(ROOT, only="structure")
    assert not any(f.file.endswith(".php") for f in errors)
    assert (ROOT / "views/index.php").is_file()


def test_format_1_every_correct_spelling_is_accepted(tmp_path):
    """A new check of the YAML must never blame a value that was correct before."""
    folder = tmp_path / ".lekalo14"
    folder.mkdir()
    spellings = ROOT.parent / "spellings"
    for name in ("project.yaml", "patterns.yaml", "exceptions.yaml",
                 "debt.yaml", "validators/spot.py"):
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text((spellings / name).read_text(encoding="utf-8"),
                          encoding="utf-8")
    config, errors = config_read(tmp_path)
    assert [str(error) for error in errors] == []
    assert [ask["name"] for ask in config.patterns["one_word_list"]["validators"]] == ["spot"]
    assert "http://example.org/a:b" in config.patterns["long_lists"]["description"]
    assert config.patterns["single_forms"]["requirements"]
    assert len(config.patterns["block_forms"]["files"]) == 2
    assert len(config.ignore) == 3

