"""Import in patterns.yaml: paths, files, names, order and the lock."""
import subprocess
from pathlib import Path

from lekalo14 import lekalo14_check
from lekalo14.change import rules_change
from lekalo14.cli import main
from lekalo14.config import config_read, resolve_imports
from lekalo14.files import assign, list_files
from lekalo14.ratchet import ratchet_result

TOOL = '''tool:
  description: Tools.
  files: "tools/{name}.py"
  comment:
    contain: "Search: *"
'''
PAY = '''payment:
  description: Payments.
  files: "pay/{name}.py"
  comment:
    contain: "Pay: *"
'''


def test_import_is_a_list_of_texts_anywhere_and_a_reserved_word(tmp_path):
    """import may stand anywhere and is a list; a pattern named import is an error."""
    good = _project(tmp_path / "good", "import:\n  - payment/patterns.yaml\n",
                    extra={"payment/patterns.yaml": PAY})
    config, errors = config_read(good)
    assert errors == [] and "payment" in config.patterns
    other = '''other:
  description: Others.
  files: "other/{name}.py"
'''
    for label, text in (("middle", TOOL + "import:\n  - payment/patterns.yaml\n" + other),
                        ("end", TOOL + other + "import:\n  - payment/patterns.yaml\n")):
        root = _project(tmp_path / label, text,
                        extra={"payment/patterns.yaml": PAY})
        config, errors = config_read(root)
        assert errors == [] and {"tool", "payment", "other"} <= set(config.patterns), (label, errors)
        assert main(["check", str(root)]) == 0
    scalar = _project(tmp_path / "scalar", "import: payment/patterns.yaml\n",
                      extra={"payment/patterns.yaml": PAY})
    assert any("list of one or more texts" in error for error in _errors(scalar)), _errors(scalar)
    empty = _project(tmp_path / "empty", "import: []\n")
    assert any("list of one or more texts" in error for error in _errors(empty)), _errors(empty)
    reserved = _project(tmp_path / "reserved", "import:\n  - payment/patterns.yaml\n",
                        extra={"payment/patterns.yaml": "import:\n  description: Bad.\n"
                                                         "  files: 'x/*.py'\n"})
    assert any("reserved" in error or "may not import" in error for error in _errors(reserved)), _errors(reserved)


def test_top_patterns_may_be_empty_without_import(tmp_path):
    """An empty top patterns.yaml stays valid; only an imported file must hold a pattern."""
    root = _project(tmp_path, "{}\n")
    config, errors = config_read(root)
    assert errors == [] and config is not None and "tool" not in config.patterns


def test_import_path_is_counted_from_the_folder_and_says_why(tmp_path):
    """Every bad import path has its own error with the import line and a repair."""
    cases = {
        "absolute": "/payment/patterns.yaml",
        "up": "../payment/patterns.yaml",
        "star": "payment/*.yaml",
        "gap": "payment/{name}.yaml",
        "address": "https://example.org/patterns.yaml",
        "backslash": "payment\\patterns.yaml",
        "suffix": "payment/patterns.yml",
        "known": "project.yaml",
        "validator": "validators/spot.yaml",
        "helper": "helpers/spot.yaml",
    }
    root = _project(tmp_path, "import:\n  - placeholder\n", extra={"payment/patterns.yaml": PAY})
    for label, path in cases.items():
        root.joinpath(".lekalo14/patterns.yaml").write_text(f"import:\n  - {path}\n")
        errors = _errors(root)
        assert any(".lekalo14/patterns.yaml:2" in error for error in errors), (label, errors)
        assert any(path.split("/")[-1] in error or path in error or "backslash" in error
                   for error in errors), (label, errors)


def test_a_missing_file_and_the_same_file_twice_are_errors_at_the_import(tmp_path):
    """A missing import names its line; the same path twice is one error."""
    missing = _project(tmp_path / "missing", "import:\n  - payment/patterns.yaml\n")
    errors = _errors(missing)
    assert any(".lekalo14/patterns.yaml:2" in error and "payment/patterns.yaml" in error
               for error in errors), errors
    twice = _project(tmp_path / "twice", "import:\n  - payment/patterns.yaml\n"
                                         "  - payment/patterns.yaml\n",
                     extra={"payment/patterns.yaml": PAY})
    errors = _errors(twice)
    assert any("same file" in error or "twice" in error for error in errors), errors


def test_an_imported_file_may_not_import_and_must_hold_a_pattern(tmp_path):
    """An imported file is patterns only, cannot import, and cannot be empty."""
    nested = _project(tmp_path / "nested", "import:\n  - payment/patterns.yaml\n",
                      extra={"payment/patterns.yaml": "import:\n  - other/patterns.yaml\n"})
    assert any("may not import" in error for error in _errors(nested)), _errors(nested)
    empty = _project(tmp_path / "empty", "import:\n  - payment/patterns.yaml\n",
                     extra={"payment/patterns.yaml": "{}\n"})
    errors = _errors(empty)
    assert any(".lekalo14/payment/patterns.yaml" in error for error in errors), errors


def test_an_unread_yaml_file_is_named_and_old_form_still_works(tmp_path):
    """An unread yaml is an error with the agreed words; the old folder form is still read."""
    new = _project(tmp_path / "new", "import:\n  - payment/patterns.yaml\n",
                   extra={"payment/patterns.yaml": PAY, "spare/patterns.yaml": TOOL})
    errors = _errors(new)
    assert any(".lekalo14/spare/patterns.yaml" in error
               and "nobody reads it; import it or remove it" in error for error in errors), errors
    old = tmp_path / "old" / "proj"
    (old / ".lekalo14/patterns").mkdir(parents=True)
    (old / ".lekalo14/project.yaml").write_text("format: 1\n")
    (old / ".lekalo14/patterns/payment.yaml").write_text(PAY)
    config, errors = config_read(old)
    assert errors == [] and "payment" in config.patterns
    both = _project(tmp_path / "both", "import:\n  - payment/patterns.yaml\n",
                    extra={"payment/patterns.yaml": PAY, "patterns/tool.yaml": TOOL})
    assert any(".lekalo14/patterns/tool.yaml" in error
               and "nobody reads it; import it or remove it" in error
               for error in _errors(both)), _errors(both)


def test_one_pattern_name_in_two_files_names_both_files_and_lines(tmp_path):
    """A repeated pattern name reports both real files and both lines."""
    root = _project(tmp_path, "import:\n  - payment/patterns.yaml\n" + TOOL,
                    extra={"payment/patterns.yaml": PAY.replace("payment:", "tool:")})
    errors = _errors(root)
    joined = "\n".join(errors)
    assert ".lekalo14/patterns.yaml:2" in joined or ".lekalo14/patterns.yaml:3" in joined, errors
    assert ".lekalo14/payment/patterns.yaml:1" in joined, errors
    assert "keep one pattern" in joined or "one definition" in joined, errors


def test_import_only_patterns_yaml_is_fine_and_reader_returns_real_places(tmp_path):
    """patterns.yaml may hold only import; the reader returns each name with its real file and line."""
    root = _project(tmp_path, "import:\n  - payment/patterns.yaml\n",
                    extra={"payment/patterns.yaml": PAY})
    config, errors = config_read(root)
    assert errors == [] and "payment" in config.patterns
    pattern = config.patterns["payment"]
    assert pattern["file"] == ".lekalo14/payment/patterns.yaml"
    assert pattern["line"] == 1
    entries = resolve_imports(root / ".lekalo14/patterns.yaml", root, root / ".lekalo14", [])
    assert [(name, file, line) for name, _body, file, line in entries] == [
        ("payment", ".lekalo14/payment/patterns.yaml", 1)]


def test_import_order_does_not_change_judging_or_messages(tmp_path):
    """Two imports in either order give the same errors in the same order."""
    files = {"a/x.py": "x = 1\n", "b/y.py": "y = 1\n"}
    extras = {"a/patterns.yaml": "a:\n  description: A.\n  files: 'a/*.py'\n",
              "b/patterns.yaml": "b:\n  description: B.\n  files: 'b/*.py'\n"}
    one = _project(tmp_path / "one", "import:\n  - a/patterns.yaml\n  - b/patterns.yaml\n",
                   files=files, extra=extras)
    two = _project(tmp_path / "two", "import:\n  - b/patterns.yaml\n  - a/patterns.yaml\n",
                   files=files, extra=extras)
    assert [str(e) for e in lekalo14_check(one)] == [str(e) for e in lekalo14_check(two)]
    assert list(config_read(one)[0].patterns) == list(config_read(two)[0].patterns)


def test_errors_and_map_name_the_real_imported_file_and_line(tmp_path, capsys):
    """A broken imported pattern, map and --profile name the real file and line."""
    root = _project(tmp_path, "import:\n  - payment/patterns.yaml\n",
                    extra={"payment/patterns.yaml": PAY + "bad:\n  description: Bad.\n"
                                                       "  files: 'pay/*.py'\n  junk: 1\n"})
    assert any(".lekalo14/payment/patterns.yaml:9" in error for error in _errors(root)), _errors(root)
    assert main(["map", str(root)]) == 1
    assert ".lekalo14/payment/patterns.yaml:9" in capsys.readouterr().out
    profile = _project(tmp_path / "profile", "import:\n  - payment/patterns.yaml\n",
                       extra={"payment/patterns.yaml": PAY})
    profile.joinpath(".lekalo14/project.yaml").write_text("format: 1\nprofile: wrong\n")
    errors = _errors(profile)
    assert any(".lekalo14/project.yaml:2" in error for error in errors), errors


def test_lock_move_between_files_keeps_rules_and_the_code(tmp_path):
    """Moving a pattern into an imported file changes neither losses nor the consent code."""
    root = _project(tmp_path, TOOL, commit=True)
    base = root / ".lekalo14/patterns.yaml"
    base.write_text("import:\n  - payment/patterns.yaml\n")
    (root / ".lekalo14/payment").mkdir()
    (root / ".lekalo14/payment/patterns.yaml").write_text(TOOL)
    result = ratchet_result(root, "HEAD")
    assert result.losses == [] and result.errors == [], (result.losses, result.errors)
    assert result.added == 0 and result.before == result.after
    assert main(["check", "--base", "HEAD", str(root)]) == 0
    # The permission code is the same for the same rules.
    old = {".lekalo14/project.yaml": b"format: 1\n",
           ".lekalo14/patterns.yaml": TOOL.encode()}
    assert rules_change(old, root, []) == []


def test_lock_splitting_one_file_into_three_imports_adds_nothing(tmp_path):
    """Splitting patterns.yaml into three imported files keeps every rule and adds none."""
    third = '''other:
  description: Others.
  files: "other/{name}.py"
  comment:
    contain: "Other: *"
'''
    root = _project(tmp_path, TOOL + PAY + third,
                    files={"tools/x.py": '"""Search: x\n"""\n',
                           "pay/a.py": '"""Pay: x\n"""\n',
                           "other/z.py": '"""Other: z\n"""\n'}, commit=True)
    (root / ".lekalo14/parts").mkdir()
    (root / ".lekalo14/parts/tool.yaml").write_text(TOOL)
    (root / ".lekalo14/parts/pay.yaml").write_text(PAY)
    (root / ".lekalo14/parts/other.yaml").write_text(third)
    (root / ".lekalo14/patterns.yaml").write_text(
        "import:\n  - parts/tool.yaml\n  - parts/pay.yaml\n  - parts/other.yaml\n")
    result = ratchet_result(root, "HEAD")
    assert result.losses == [] and result.errors == [], (result.losses, result.errors)
    assert result.added == 0 and result.before == result.after


def test_lock_removing_an_import_loses_every_rule_of_that_file(tmp_path):
    """Removing an import and its file loses the rules and names the imported file."""
    root = _project(tmp_path, "import:\n  - payment/patterns.yaml\n",
                    files={"pay/a.py": '"""Pay: x\n"""\n'},
                    extra={"payment/patterns.yaml": PAY}, commit=True)
    root.joinpath(".lekalo14/patterns.yaml").write_text(TOOL)
    (root / ".lekalo14/payment/patterns.yaml").unlink()
    (root / ".lekalo14/payment").rmdir()
    result = ratchet_result(root, "HEAD")
    assert any("Pay: *" in loss.detail for loss in result.losses), result.losses
    assert main(["check", "--base", "HEAD", str(root)]) == 1


def test_lock_a_gone_import_file_stops_and_is_never_zero_lost(tmp_path, capsys):
    """A new import whose file is missing stops the check and never reports zero lost."""
    root = _project(tmp_path, "import:\n  - payment/patterns.yaml\n",
                    extra={"payment/patterns.yaml": PAY}, commit=True)
    (root / ".lekalo14/payment/patterns.yaml").unlink()
    result = ratchet_result(root, "HEAD")
    assert result.status == "unreadable-now"
    assert main(["check", "--base", "HEAD", str(root)]) == 1
    out = capsys.readouterr().out
    assert "0 lost" not in out and "STOPPED" in out, out


def test_lock_old_form_and_new_imports_compare_equal(tmp_path):
    """The old folder form and new imports compare equal when the rules are equal."""
    root = tmp_path / "proj"
    root.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    (root / ".lekalo14/patterns").mkdir(parents=True)
    (root / ".lekalo14/project.yaml").write_text("format: 1\n")
    (root / ".lekalo14/patterns/payment.yaml").write_text(PAY)
    _commit(root, "old form")
    (root / ".lekalo14/patterns/payment.yaml").unlink()
    (root / ".lekalo14/payment").mkdir()
    (root / ".lekalo14/payment/patterns.yaml").write_text(PAY)
    (root / ".lekalo14/patterns.yaml").write_text("import:\n  - payment/patterns.yaml\n")
    result = ratchet_result(root, "HEAD")
    assert result.losses == [] and result.errors == [], (result.losses, result.errors)
    assert result.added == 0 and result.before == result.after
    assert main(["check", "--base", "HEAD", str(root)]) == 0


def test_lock_a_moved_and_weakened_pattern_names_both_files(tmp_path):
    """A pattern moved and weakened shows BEFORE in the old file and AFTER in the new one."""
    root = _project(tmp_path, TOOL, commit=True)
    (root / ".lekalo14/payment").mkdir()
    (root / ".lekalo14/payment/patterns.yaml").write_text(
        TOOL.split("  comment:")[0])
    (root / ".lekalo14/patterns.yaml").write_text("import:\n  - payment/patterns.yaml\n")
    shown = "\n".join(rules_change(
        {".lekalo14/patterns.yaml": TOOL.encode()}, root,
        ['tools/x.py: "Search: *" is no longer checked in its comments (pattern tool)']))
    assert "BEFORE, .lekalo14/patterns.yaml:" in shown, shown
    assert "AFTER, .lekalo14/payment/patterns.yaml:" in shown, shown
    assert main(["check", "--base", "HEAD", str(root)]) == 1


def test_lost_rule_output_puts_lines_back_into_the_imported_file(tmp_path, capsys):
    """The lost-rule message names the imported file as the place to put lines back."""
    root = _project(tmp_path, "import:\n  - payment/patterns.yaml\n",
                    files={"pay/a.py": '"""Pay: x\n"""\n'},
                    extra={"payment/patterns.yaml": PAY}, commit=True)
    (root / ".lekalo14/payment/patterns.yaml").write_text(PAY.split("  comment:")[0])
    assert main(["check", "--base", "HEAD", str(root)]) == 1
    out = capsys.readouterr().out
    assert "Put the lines marked + back into .lekalo14/payment/patterns.yaml:" in out, out
    assert "BEFORE, .lekalo14/payment/patterns.yaml:" in out, out
    assert "AFTER, .lekalo14/payment/patterns.yaml:" in out, out


def test_init_writes_no_import(tmp_path, capsys):
    """init writes a plain patterns.yaml and never adds an import."""
    root = tmp_path / "fresh"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    (root / "app").mkdir()
    (root / "app/x.py").write_text('"""App."""\n')
    _commit(root, "base")
    assert main(["init", str(root)]) == 0
    text = (root / ".lekalo14/patterns.yaml").read_text()
    assert "import:" not in text
    assert "patterns.yaml" in capsys.readouterr().out


def test_an_empty_imported_file_is_an_error(tmp_path):
    """An imported file with no patterns is an error naming that file."""
    root = _project(tmp_path, "import:\n  - payment/patterns.yaml\n",
                    extra={"payment/patterns.yaml": ""})
    errors = _errors(root)
    assert any(".lekalo14/payment/patterns.yaml" in error for error in errors), errors


def test_an_import_through_a_symlink_is_an_error_at_the_import_line(tmp_path):
    """A symlink on the way to an imported file is named at the import line and not read."""
    root = _project(tmp_path, "import:\n  - payment/patterns.yaml\n")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "patterns.yaml").write_text(PAY)
    (root / ".lekalo14/payment").symlink_to(outside, target_is_directory=True)
    errors = _errors(root)
    assert any(".lekalo14/patterns.yaml:2" in error and "symbolic link" in error
               for error in errors), errors
    config, _errors_again = config_read(root)
    assert config is None or "payment" not in config.patterns


def test_anchors_aliases_and_tags_in_imported_files_are_errors(tmp_path):
    """Anchors, aliases and tags do not cross or enter imported files."""
    anchor = _project(tmp_path / "anchor", "import:\n  - a/patterns.yaml\n"
                                             "  - b/patterns.yaml\n",
                      extra={"a/patterns.yaml": "tool: &same\n  description: T.\n"
                                               "  files: 'app/*.py'\n",
                             "b/patterns.yaml": "other: *same\n"})
    errors = _errors(anchor)
    assert any(".lekalo14/a/patterns.yaml" in error and "anchor" in error for error in errors), errors
    assert any(".lekalo14/b/patterns.yaml" in error for error in errors), errors
    tag = _project(tmp_path / "tag", "import:\n  - a/patterns.yaml\n",
                   extra={"a/patterns.yaml": "tool:\n  description: !!str T.\n"
                                            "  files: 'app/*.py'\n"})
    assert any(".lekalo14/a/patterns.yaml" in error and "tag" in error
               for error in _errors(tag)), _errors(tag)


def test_deep_yaml_is_an_error_not_a_crash_and_a_huge_value_reads(tmp_path):
    """A deeply nested import is an error; a huge imported value is read safely."""
    deep = _project(tmp_path / "deep", "import:\n  - payment/patterns.yaml\n",
                    extra={"payment/patterns.yaml": "x: " + "[" * 1200 + "]" * 1200 + "\n"})
    errors = _errors(deep)
    assert errors and any(".lekalo14/payment/patterns.yaml" in error for error in errors), errors
    huge = _project(tmp_path / "huge", "import:\n  - payment/patterns.yaml\n",
                    extra={"payment/patterns.yaml": "payment:\n  description: "
                                                   + "x" * 100_000 + ".\n"
                                                   "  files: 'pay/*.py'\n"})
    config, errors = config_read(huge)
    assert errors == [] and "payment" in config.patterns


def test_names_differing_only_by_case_or_unicode_are_both_judged(tmp_path):
    """Look-alike names never shadow each other; every pattern judges its files."""
    root = _project(tmp_path, "import:\n  - a/patterns.yaml\n  - b/patterns.yaml\n",
                    files={"app/x.py": "x = 1\n", "app/y.py": "y = 1\n"},
                    extra={"a/patterns.yaml": "tool:\n  description: Weak.\n"
                                             "  files: 'app/*.py'\n"
                                             "  text:\n    contain: 'Weak: *'\n"
                                             "cafe\u0301:\n  description: Composed.\n"
                                             "  files: 'app/y.py'\n"
                                             "  text:\n    contain: 'One: *'\n",
                             "b/patterns.yaml": "Tool:\n  description: Strong.\n"
                                                "  files: 'app/*.py'\n"
                                                "  text:\n    contain: 'Strong: *'\n"
                                                "caf\u00e9:\n  description: Precomposed.\n"
                                                "  files: 'app/y.py'\n"
                                                "  text:\n    contain: 'Two: *'\n"})
    config, errors = config_read(root)
    assert errors == [] and {"tool", "Tool", "cafe\u0301", "caf\u00e9"} <= set(config.patterns)
    joined = "\n".join(lekalo14_check(root))
    for name in ("tool", "Tool", "cafe\u0301", "caf\u00e9"):
        assert name in joined, (name, joined)


def test_changed_permission_code_only_when_rules_changed(tmp_path):
    """Moving a pattern unchanged keeps the code; weakening it changes the code."""
    root = _project(tmp_path, TOOL, commit=True)
    unchanged = ratchet_result(root, "HEAD").code
    (root / ".lekalo14/payment").mkdir()
    (root / ".lekalo14/payment/patterns.yaml").write_text(TOOL)
    (root / ".lekalo14/patterns.yaml").write_text("import:\n  - payment/patterns.yaml\n")
    moved = ratchet_result(root, "HEAD")
    assert moved.losses == [] and moved.code == unchanged
    (root / ".lekalo14/payment/patterns.yaml").write_text(TOOL.split("  comment:")[0])
    weakened = ratchet_result(root, "HEAD")
    assert weakened.losses and weakened.code != unchanged


def test_removing_only_the_import_line_stops_on_the_unread_file(tmp_path, capsys):
    """An import line removed while its file stays is an unread-file error, not a pass."""
    root = _project(tmp_path, "import:\n  - payment/patterns.yaml\n",
                    files={"pay/a.py": '"""Pay: x\n"""\n'},
                    extra={"payment/patterns.yaml": PAY}, commit=True)
    (root / ".lekalo14/patterns.yaml").write_text(TOOL)
    assert main(["check", "--base", "HEAD", str(root)]) == 1
    out = capsys.readouterr().out
    assert "nobody reads it; import it or remove it" in out, out
    assert "0 lost" not in out, out


def test_a_file_fault_shows_the_rule_from_the_imported_file(tmp_path, capsys):
    """A file error shows the rule as written in its real imported file."""
    root = _project(tmp_path, "import:\n  - payment/patterns.yaml\n",
                    files={"pay/a.py": "Pay: wrong\n"},
                    extra={"payment/patterns.yaml": PAY}, commit=True)
    assert main(["check", "--base", "HEAD", str(root)]) == 1
    out = capsys.readouterr().out
    assert "The rule, .lekalo14/payment/patterns.yaml:" in out, out


def test_package_own_imported_patterns_are_owned_by_lekalo():
    """The system lekalo pattern owns imported files as it owns patterns.yaml."""
    root = Path(__file__).resolve().parents[1]
    config, errors = config_read(root)
    assert errors == []
    imported = sorted(pattern["file"] for pattern in config.patterns.values()
                      if pattern["file"].startswith(".lekalo14/patterns/"))
    assert imported, "the package should use its own import feature"
    names, _expected, error = list_files(root)
    assert error is None
    infos, errors = assign(root, names, config)
    assert errors == []
    owners = {info.path: info.owner for info in infos}
    assert owners[".lekalo14/patterns.yaml"] == "lekalo"
    for rel in imported:
        assert owners[rel] == "lekalo", (rel, owners.get(rel))


def _project(tmp_path, patterns, files=None, extra=None, commit=False):
    """A project with a .lekalo14 folder, optional extra files and a base commit."""
    root = tmp_path / "proj"
    root.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    for name, text in (files or {}).items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    folder = root / ".lekalo14"
    folder.mkdir()
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(patterns)
    for name, text in (extra or {}).items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    if commit:
        _commit(root, "base")
    return root


def _commit(root, message):
    """Stage everything and commit it."""
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", message], cwd=root, check=True)


def _errors(root):
    """The errors of the project reader, as text."""
    _config, errors = config_read(root)
    return [str(error) for error in errors]
