"""The kind of a design pattern: a word of the list, its purpose and the lock."""
import re
from pathlib import Path

import pytest

from lekalo14.cli import main
from lekalo14.kinds import CUSTOM, KINDS, PURPOSE, SOURCES, kind_title, kinds_page
from lekalo14.ratchet import ratchet_result
from tests.test_design import DESIGN, _column, _commit, _errors, _project

HOME = Path(__file__).resolve().parents[1]


def test_the_page_is_written_from_the_list():
    """docs/design_pattern_kinds.md says exactly what the check knows."""
    assert (HOME / "docs/design_pattern_kinds.md").read_text(encoding="utf-8") == kinds_page()


def test_every_kind_has_one_place_a_purpose_and_a_source():
    """No word stands twice, and only custom has no book."""
    names = [name for group in KINDS.values() for name in group]
    assert len(names) == len(set(names))
    assert all(re.fullmatch(r"[a-z]+(_[a-z]+)*", name) and PURPOSE[name] for name in names)
    sources = {name: source for group in KINDS.values() for name, (source, _purpose) in group.items()}
    assert {source for name, source in sources.items() if name != CUSTOM} == set(SOURCES)
    assert sources[CUSTOM] == ""


@pytest.mark.parametrize("line, said", [
    ("", "api has no kind: write kind: custom, or the known pattern it follows"),
    ("  kind: registri\n", "'registri' is no known pattern: write kind: registry"),
    ("  kind: Gateway\n", "'Gateway' is no known pattern: write kind: gateway"),
    ("  kind: qqqq\n", "'qqqq' is no known pattern: write kind: custom"),
])
def test_a_missing_or_unknown_kind_is_an_error_at_its_line(tmp_path, line, said):
    """The error names the design pattern, the line and what to write."""
    found = _errors(_project(tmp_path, design=DESIGN.replace("  kind: gateway\n", line, 1)))
    assert len(found) == 1 and said in found[0]
    assert found[0].startswith(f".lekalo14/design_patterns.yaml:{3 if line else 1}  ")


def test_a_base_without_kinds_is_read_and_nothing_is_lost(tmp_path):
    """The deploy before 1.3.2 has no kinds: adding them, or another one later, is no loss."""
    root = _project(tmp_path, design=re.sub(r"  kind: \w+\n", "", DESIGN))
    for design in (DESIGN, DESIGN.replace("kind: gateway", "kind: facade")):
        (root / ".lekalo14/design_patterns.yaml").write_text(_column(design))
        result = ratchet_result(root, "HEAD")
        assert result.losses == [] and result.errors == []
        assert _errors(root) == []
        _commit(root)


def test_the_official_names():
    """A name is written as its book writes it, and no two kinds share one."""
    assert [kind_title(one) for one in ("registry", "chain_of_responsibility", "cqrs", "half_sync_half_async")] == [
        "Registry", "Chain of Responsibility", "CQRS", "Half-Sync/Half-Async"]
    assert len({kind_title(one) for one in PURPOSE}) == len(PURPOSE)


def test_map_is_silent_about_custom(tmp_path, capsys, monkeypatch):
    """custom has no purpose to tell: the description says it."""
    monkeypatch.chdir(_project(tmp_path, design=DESIGN.replace("kind: adapter", "kind: custom")))
    assert main(["map", "integration"]) == 0
    out = capsys.readouterr().out
    assert "custom" not in out and "gateway, a known pattern: wraps access" in out
