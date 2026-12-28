"""The kind of a design pattern: a word of the list, its purpose and the lock."""
import re
from pathlib import Path

import pytest

from lekalo14.cli import main
from lekalo14.config import config_read
from lekalo14.kinds import CUSTOM, KINDS, PURPOSE, SOURCES, kind_roles, kind_title, kinds_page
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


def test_every_known_pattern_has_roles_and_custom_has_none():
    """The roles are constants, each a word its book uses; none stands twice in one pattern."""
    assert kind_roles(CUSTOM) == ()
    for name in set(PURPOSE) - {CUSTOM}:
        roles = kind_roles(name)
        assert roles and len(set(roles)) == len(roles), name
        assert all(re.fullmatch(r"[A-Z][A-Za-z]+", role) for role in roles), roles
    assert kind_roles("proxy") == ("Subject", "Proxy", "RealSubject")
    assert kind_roles("cache_aside") == ("CacheAside",)


ROLES = DESIGN.replace("kind: adapter\n  patterns: [api, callback | redirect, errors]",
                       "kind: adapter\n  patterns:\n    - api: Adapter\n    - callback | redirect: Client\n    - errors")


def test_a_role_stands_beside_a_pattern(tmp_path):
    """A role of the known pattern is taken, and the lock loses nothing by it."""
    root = _project(tmp_path)
    (root / ".lekalo14/design_patterns.yaml").write_text(ROLES)
    config, errors = config_read(root)
    assert errors == []
    assert [(role.names, role.mark, role.title) for role in config.designs["integration"].roles] == [
        (("api",), "", "Adapter"), (("callback", "redirect"), "|", "Client"), (("errors",), "", "")]
    result = ratchet_result(root, "HEAD")
    assert result.losses == [] and result.errors == []


@pytest.mark.parametrize("old, new, said", [
    ("api: Adapter", "api: Helper", "'Helper' is no role of adapter: write Target or Adapter or Adaptee or Client, or only - api"),
    ("api: Adapter", "api: adapter", "'adapter' is no role of adapter"),
    ("api: Adapter", "api: Proxy", "'Proxy' is no role of adapter"),
    ("api: Adapter", "api:", "expected a value after the colon"),
    ("kind: adapter", "kind: custom", "'Adapter' is no role: custom follows no known pattern"),
    ("api: Adapter", "ap!: Adapter", "'ap!' cannot stand in the list"),
])
def test_a_role_of_no_book_or_of_another_pattern_is_an_error_at_its_line(tmp_path, old, new, said):
    """Only the constants of this kind are taken, letter by letter."""
    root = _project(tmp_path)
    (root / ".lekalo14/design_patterns.yaml").write_text(ROLES.replace(old, new))
    found = [str(one) for one in config_read(root)[1]]
    assert any(said in one and one.startswith(".lekalo14/design_patterns.yaml:9  ") for one in found), found
