"""Many patterns per file: every pattern judges with its own captures."""
import subprocess

from lekalo14 import lekalo14_check
from lekalo14.cli import main
from lekalo14.files import assign, list_files
from lekalo14.judge import _ambiguous
from lekalo14.config import config_read
from lekalo14.ratchet import ratchet_result


def test_every_pattern_judges_with_its_own_captures(tmp_path, capsys):
    """A file under two patterns must satisfy both, each with its own gap bindings."""
    root = _repo(tmp_path, {"app/a_b.py": "# Name: a_b\n# Part: a/b\n"}, """whole:
  description: Whole names.
  files: "app/{name}.py"
  comment:
    contain: "Name: {name}"
part:
  description: Parts.
  files: "app/{topic}_{matter}.py"
  comment:
    contain: "Part: {topic}/{matter}"
""")
    assert lekalo14_check(root) == []
    root.joinpath("app/a_b.py").write_text("# Name: a_b\n")
    errors = lekalo14_check(root)
    assert any("pattern part" in error and "Part: {topic}/{matter}" in error
               for error in errors)
    assert any("add the line" in error for error in errors)
    assert not any("pattern whole" in error for error in errors)


def test_same_validator_same_arguments_runs_once_and_names_both(tmp_path):
    """One validator run answers two patterns, with a fault naming each pattern."""
    validator = '''"""Spot."""

from pathlib import Path

BAD = "bad"


def spot_check(file):
    """Spot."""
    if str(file.path) == "app/x.py" and file.anywhere.endswith("\\n") \
            and (Path(file.root) / "app/x.py").is_file():
        with (Path(file.root) / "calls.txt").open("a", encoding="utf-8") as out:
            out.write("one\\n")
    return "bad" if "bad" in file.anywhere else True
'''
    root = _repo(tmp_path, {"app/x.py": "bad\n"}, """left:
  description: Left.
  files: "app/{name}.py"
  validators: [spot_check]
right:
  description: Right.
  files: "app/x.py"
  validators: [spot_check]
""", {"validators/spot_check.py": validator})
    errors = lekalo14_check(root)
    assert any("pattern left" in error for error in errors)
    assert any("pattern right" in error for error in errors)
    assert len(root.joinpath("calls.txt").read_text().splitlines()) == 1


def test_exact_contradiction_is_one_fault_of_the_patterns(tmp_path):
    """Exact contain and not_contain in one place name both patterns and no file."""
    root = _repo(tmp_path, {"app/x.py": "Search: x\n"}, """needs:
  description: Needs search.
  files: "app/{name}.py"
  comment:
    contain: "Search: *"
forbids:
  description: Forbids search.
  files: "app/*.py"
  comment:
    not_contain: "Search: *"
""")
    errors = lekalo14_check(root)
    contradictions = [error for error in errors if "contradict" in error]
    assert len(contradictions) == 1
    assert "needs" in contradictions[0] and "forbids" in contradictions[0]
    assert "app/x.py:" not in contradictions[0]
    assert "Search: *" in contradictions[0]
    assert any("contradict" in error
               for error in lekalo14_check(root, only="patterns"))


def test_a_near_contradiction_is_not_guessed(tmp_path):
    """Different words in contain and not_contain are not called a contradiction."""
    root = _repo(tmp_path, {"app/x.py": "Search: two\n"}, """needs:
  description: Needs search.
  files: "app/{name}.py"
  comment:
    contain: "Search: *"
forbids:
  description: Forbids one.
  files: "app/*.py"
  comment:
    not_contain: "Search: one"
""")
    assert not any("contradict" in error for error in lekalo14_check(root))


def test_an_exception_for_one_pattern_does_not_silence_another(tmp_path):
    """Exceptions and debt are per file and pattern, never per fault text alone."""
    root = _repo(tmp_path, {"app/x.py": '"""Read."""\n'}, """left:
  description: Left.
  files: "app/{name}.py"
  comment:
    contain: "Search: *"
right:
  description: Right.
  files: "app/x.py"
  comment:
    contain: "Search: *"
""")
    exceptions = root / ".lekalo14" / "exceptions.yaml"
    exceptions.write_text(
        'app/x.py:\n  "Search: * (pattern left)": old left rule\n')
    errors = lekalo14_check(root)
    assert len(errors) == 1 and "pattern right" in errors[0]
    exceptions.unlink()
    root.joinpath(".lekalo14/debt.yaml").write_text(
        'app/x.py:\n  "Search: * (pattern left)": "Search: *"\n')
    errors = lekalo14_check(root)
    assert len(errors) == 1 and "pattern right" in errors[0]


def test_new_pattern_over_covered_files_loses_nothing(tmp_path):
    """A new pattern, even with demands, takes nothing from a file already covered."""
    root = _repo(tmp_path, {"app/x.py": "x = 1\nSearch: x\n"}, """tool:
  description: Tools.
  files: "app/*.py"
  comment:
    contain: "Search: *"
""")
    _commit(root, "base")
    root.joinpath(".lekalo14/patterns.yaml").write_text(
        root.joinpath(".lekalo14/patterns.yaml").read_text()
        + '\nextra:\n  description: Extra.\n  files: "app/x.py"\n'
          "  text:\n    contain: \"x = *\"\n")
    result = ratchet_result(root, "HEAD")
    assert result.losses == []


def test_a_narrowed_pattern_keeps_a_demand_another_pattern_still_makes(tmp_path, capsys):
    """A kept demand is still a move and still needs a person's permission code."""
    root = _repo(tmp_path, {"app/x.py": '"""Search: x\n"""\n'}, """tool:
  description: Tools.
  files: "app/*.py"
  comment:
    contain: "Search: *"
extra:
  description: Extra.
  files: "app/x.py"
  comment:
    contain: "Search: *"
""")
    _commit(root, "base")
    root.joinpath(".lekalo14/patterns.yaml").write_text("""tool:
  description: Tools.
  files: "app/y.py"
  comment:
    contain: "Search: *"
extra:
  description: Extra.
  files: "app/x.py"
  comment:
    contain: "Search: *"
""")
    result = ratchet_result(root, "HEAD")
    assert any("moved from pattern tool to extra" in loss.detail
               and "every demand kept" in loss.detail for loss in result.losses)
    assert main(["check", "--base", "HEAD", str(root)]) == 1
    assert "LOST" in capsys.readouterr().out


def test_a_wide_empty_pattern_is_named_as_a_note_with_its_files(tmp_path, capsys):
    """A new empty catch-all note names the old unowned files it now covers."""
    root = _repo(tmp_path, {"app/stray.txt": "x = 1\n", "app/a.py": "x = 1\n"}, """tool:
  description: Tools.
  files: "app/*.py"
""")
    _commit(root, "base")
    root.joinpath(".lekalo14/patterns.yaml").write_text(
        root.joinpath(".lekalo14/patterns.yaml").read_text()
        + 'wide:\n  description: Every file.\n  files: "app/**"\n')
    result = ratchet_result(root, "HEAD")
    assert result.losses == []
    note = "pattern wide now covers files that had no pattern and demands nothing"
    assert any(line.endswith(": app/stray.txt") for line in result.notes)
    assert any(note in line and "app/stray.txt" in line for line in result.notes)
    assert not any("app/a.py" in line for line in result.notes)
    assert main(["check", "--base", "HEAD", str(root)]) == 0
    out = capsys.readouterr().out
    assert note in out and "app/stray.txt" in out


def test_widened_empty_pattern_also_gets_the_note(tmp_path):
    """An old empty pattern widened over unowned files is named as a note too."""
    root = _repo(tmp_path, {"app/stray.txt": "x = 1\n"}, """tool:
  description: Tools.
  files: "app/*.py"
""")
    _commit(root, "base")
    root.joinpath(".lekalo14/patterns.yaml").write_text(
        "tool:\n  description: Tools.\n  files: 'app/**'\n")
    result = ratchet_result(root, "HEAD")
    assert any("pattern tool now covers files that had no pattern" in line
               and "app/stray.txt" in line for line in result.notes)


def test_map_shows_all_patterns_and_the_sum_of_their_demands(tmp_path, capsys, monkeypatch):
    """map on a path shows each pattern and the sum of all its demands."""
    root = _repo(tmp_path, {"app/payment_/pay.py": '"""Search: pay\nwrites_log\n"""\n'}, """python_file:
  description: Python files.
  files: "app/**/*.py"
  comment:
    contain: "Search: *"
payment:
  description: Payment files.
  files: "app/payment_/*.py"
  text:
    contain: "writes_log"
""")
    monkeypatch.chdir(root)
    assert main(["map", "app/payment_/pay.py"]) == 0
    out = capsys.readouterr().out
    assert "app/payment_/pay.py -> python_file, payment" in out
    assert "pattern python_file" in out and "pattern payment" in out
    assert "python_file: comment: contain Search: *" in out
    assert "payment: text: contain writes_log" in out
    assert "demands: 2" in out


def test_two_patterns_are_ambiguous_but_one_pattern_with_a_system_pattern_is_not(tmp_path):
    """A second project pattern changes fault naming; a system pattern alone does not."""
    root = _repo(tmp_path, {"app/x.py": "", "README.md": ""}, """left:
  description: Left.
  files: "app/{name}.py"
  comment:
    contain: "Search: *"
right:
  description: Right.
  files: "app/x.py"
  comment:
    contain: "Search: *"
readme:
  description: Readme.
  files: README.md
""")
    config, errors = config_read(root)
    assert errors == []
    infos, _faults = assign(root, list_files(root)[0], config)
    by_path = {info.path: info for info in infos}
    assert _ambiguous(by_path["app/x.py"], config)
    assert not _ambiguous(by_path["README.md"], config)


def test_init_still_proposes_no_overlapping_patterns(tmp_path):
    """init writes patterns that no file matches more than once."""
    root = tmp_path / "fresh"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    (root / "app").mkdir()
    for name in "abcdefghij":
        (root / f"app/{name}.py").write_text(f'"""Search: app {name}."""\n')
    assert main(["init", str(root)]) == 0
    config, errors = config_read(root)
    assert errors == []
    names, _expected, fault = list_files(root)
    assert fault is None
    infos, _faults = assign(root, names, config)
    assert all(len([name for name, captures in info.matches
                    if not config.patterns[name].get("builtin")]) <= 1 for info in infos)


def _repo(tmp_path, files, patterns, extra=None):
    """Create a git project with files, patterns and optional extra folder files."""
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    folder = root / ".lekalo14"
    folder.mkdir(exist_ok=True)
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(patterns)
    for name, text in (extra or {}).items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return root


def _commit(root, message):
    """Commit everything with a throwaway identity."""
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", message], cwd=root, check=True)
