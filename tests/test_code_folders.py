"""Validators and helpers in subfolders of .lekalo14/."""
import os
import subprocess

from lekalo14 import lekalo14_check
from lekalo14.cli import main
from lekalo14.config import config_read
from lekalo14.ratchet import ratchet_result

TOOL = '''tool:
  description: Tools.
  files: "tools/{name}.py"
'''

HELPER = '''"""Clean text."""


def text_clean(text):
    """Clean text."""
    return text.strip()
'''

VALIDATOR = '''"""Check text."""
from ..helpers.text_clean import text_clean

BAD = "Search: x\\n"


def spot_check(file):
    """Check text."""
    return "bad" if text_clean(file.text) else True
'''


def test_validator_and_helper_in_subfolders_work(tmp_path):
    """A validator in a folder imports a helper in a folder and runs on files."""
    root = _project(tmp_path, TOOL + "  validators: [integration/spot_check]\n",
                    {".lekalo14/helpers/integration/text_clean.py": HELPER,
                     ".lekalo14/validators/integration/spot_check.py": VALIDATOR.replace(
                         "helpers.text_clean", "helpers.integration.text_clean")},
                    {"tools/x.py": '"""Search: x\n"""\n'})
    config, errors = config_read(root)
    assert errors == [] and "integration/spot_check" in config.patterns["tool"]["validators"][0]["name"]
    assert set(config.code_hashes) == {
        "validators/integration/spot_check.py",
        "helpers/integration/text_clean.py",
    }
    assert lekalo14_check(root) == []
    assert main(["check", str(root)]) == 0


def test_same_last_name_in_two_folders_is_two_validators(tmp_path):
    """Two validators with the same last name in different folders both run and name their folder."""
    one = VALIDATOR.replace("Search: x", "Alpha: x").replace(
        "spot_check", "spot_check").replace("helpers.text_clean", "helpers.alpha_value")
    two = VALIDATOR.replace("Search: x", "Beta: x").replace(
        "spot_check", "spot_check").replace("helpers.text_clean", "helpers.beta_value")
    helper_one = HELPER.replace("text_clean", "alpha_value")
    helper_two = HELPER.replace("text_clean", "beta_value")
    root = _project(tmp_path, TOOL + "  validators: [a/spot_check, b/spot_check]\n",
                    {".lekalo14/helpers/alpha_value.py": helper_one,
                     ".lekalo14/helpers/beta_value.py": helper_two,
                     ".lekalo14/validators/a/spot_check.py": one,
                     ".lekalo14/validators/b/spot_check.py": two},
                    {"tools/x.py": '"""Alpha: x\n"""\n'})
    errors = lekalo14_check(root)
    assert any(".lekalo14/validators/a/spot_check.py" in str(error) for error in errors), errors
    assert any("a/spot_check" in str(error) for error in errors), errors
    root.joinpath("tools/x.py").write_text('"""Beta: x\n"""\n')
    errors = lekalo14_check(root)
    assert any(".lekalo14/validators/b/spot_check.py" in str(error) for error in errors), errors
    assert any("b/spot_check" in str(error) for error in errors), errors


def test_missing_subfolder_validator_error_names_full_path(tmp_path):
    """A validator name written without its folder points at the full path in the error."""
    root = _project(tmp_path, TOOL + "  validators: [callback_signed]\n",
                    {".lekalo14/validators/integration/callback_signed.py":
                     VALIDATOR.replace("spot_check", "callback_signed")},
                    {})
    _config, errors = config_read(root)
    assert any(".lekalo14/validators/integration/callback_signed.py" in error.expected
               and "integration/callback_signed" in error.fix for error in errors), errors


def test_validator_paths_cannot_leave_or_use_a_gap(tmp_path):
    """Validator names refuse .., absolute paths, gaps and the .py suffix."""
    for name in ("../escape", "/abs", "integration/*", "integration/spot_check.py",
                 "integration//spot_check", "Integration/spot_check"):
        root = _project(tmp_path / name.replace("/", "_").replace(".", "_"),
                        TOOL + f"  validators: [{name}]\n", {}, {})
        _config, errors = config_read(root)
        assert any(error.file == ".lekalo14/patterns.yaml" for error in errors), (name, errors)


def test_symlink_validator_is_refused(tmp_path):
    """A symlink in .lekalo14/validators is an error even when its target is a real file."""
    root = _project(tmp_path, TOOL + "  validators: [link_check]\n",
                    {".lekalo14/validators/real_check.py":
                     VALIDATOR.replace("spot_check", "real_check")}, {})
    os.symlink(root / ".lekalo14/validators/real_check.py",
               root / ".lekalo14/validators/link_check.py")
    _config, errors = config_read(root)
    assert any(".lekalo14/validators/link_check.py" in error.file
               and "symlink" in (error.expected + error.fix) for error in errors), errors


def test_unused_subfolder_validator_and_helper_are_shown_by_map(tmp_path, capsys):
    """Unused code in subfolders is allowed, and map names its whole relative path."""
    root = _project(tmp_path, TOOL,
                    {".lekalo14/validators/integration/unused_check.py":
                     VALIDATOR.replace("spot_check", "unused_check"),
                     ".lekalo14/helpers/integration/unused_helper.py":
                     HELPER.replace("text_clean", "unused_helper")}, {})
    assert lekalo14_check(root) == []
    assert main(["map", str(root)]) == 0
    out = capsys.readouterr().out
    assert "unused validator: integration/unused_check" in out, out
    assert "unused helper: integration/unused_helper" in out, out


def test_map_names_a_subfolder_helper_user(tmp_path, capsys):
    """Map shows a subfolder helper used by a subfolder validator."""
    root = _project(tmp_path, TOOL + "  validators: [integration/spot_check]\n",
                    {".lekalo14/helpers/integration/text_clean.py": HELPER,
                     ".lekalo14/validators/integration/spot_check.py": VALIDATOR.replace(
                         "helpers.text_clean", "helpers.integration.text_clean")}, {})
    assert main(["map", str(root)]) == 0
    out = capsys.readouterr().out
    assert "helper integration/text_clean: used by integration/spot_check" in out, out


def test_moving_validator_and_helper_into_folders_keeps_rules_and_code(tmp_path):
    """Moving code into folders and updating names is not a loss and keeps the permission code."""
    root = _project(tmp_path, TOOL + "  validators: [spot_check]\n",
                    {".lekalo14/helpers/text_clean.py": HELPER,
                     ".lekalo14/validators/spot_check.py": VALIDATOR},
                    {"tools/x.py": '"""Search: x\n"""\n'}, commit=True)
    first = ratchet_result(root, "HEAD")
    (root / ".lekalo14/validators/integration").mkdir()
    (root / ".lekalo14/validators/spot_check.py").rename(
        root / ".lekalo14/validators/integration/spot_check.py")
    root.joinpath(".lekalo14/patterns.yaml").write_text(
        TOOL + "  validators: [integration/spot_check]\n")
    moved = ratchet_result(root, "HEAD")
    assert moved.losses == [] and moved.added == 0, moved.losses
    assert moved.code == first.code
    (root / ".lekalo14/helpers/integration").mkdir()
    (root / ".lekalo14/helpers/text_clean.py").rename(
        root / ".lekalo14/helpers/integration/text_clean.py")
    validator = root / ".lekalo14/validators/integration/spot_check.py"
    validator.write_text(validator.read_text().replace(
        "helpers.text_clean", "helpers.integration.text_clean"))
    both = ratchet_result(root, "HEAD")
    assert both.losses == [] and both.added == 0, both.losses
    assert both.code == first.code
    assert main(["check", "--base", "HEAD", str(root)]) == 0


def test_moved_and_changed_validator_is_a_text_change_loss(tmp_path):
    """Moving a validator and changing its text is the usual text-changed loss."""
    root = _project(tmp_path, TOOL + "  validators: [spot_check]\n",
                    {".lekalo14/helpers/text_clean.py": HELPER,
                     ".lekalo14/validators/spot_check.py": VALIDATOR},
                    {"tools/x.py": '"""Search: x\n"""\n'}, commit=True)
    first = ratchet_result(root, "HEAD")
    (root / ".lekalo14/validators/integration").mkdir()
    (root / ".lekalo14/validators/spot_check.py").rename(
        root / ".lekalo14/validators/integration/spot_check.py")
    validator = root / ".lekalo14/validators/integration/spot_check.py"
    validator.write_text(validator.read_text().replace(
        "helpers.text_clean", "helpers.integration.text_clean").replace(
        "return \"bad\" if text_clean(file.text) else True",
        "return \"worse\" if text_clean(file.text) else True"))
    root.joinpath(".lekalo14/patterns.yaml").write_text(
        TOOL + "  validators: [integration/spot_check]\n")
    result = ratchet_result(root, "HEAD")
    assert any("text changed" in loss.detail for loss in result.losses), result.losses
    assert any("integration/spot_check" in loss.detail for loss in result.losses), result.losses
    assert result.code != first.code


def test_subfolder_validator_bad_proof_uses_the_folder(tmp_path):
    """A subfolder validator that lets its BAD sample through is an error at its full path."""
    validator = VALIDATOR.replace("helpers.text_clean", "helpers.integration.text_clean").replace(
        'return "bad" if text_clean(file.text) else True', "return True")
    root = _project(tmp_path, TOOL + "  validators: [integration/spot_check]\n",
                    {".lekalo14/helpers/integration/text_clean.py": HELPER,
                     ".lekalo14/validators/integration/spot_check.py": validator},
                    {"tools/x.py": '"""Search: x\n"""\n'})
    errors = lekalo14_check(root)
    assert any(".lekalo14/validators/integration/spot_check.py" in str(error)
               and "BAD sample" in str(error) for error in errors), errors


def test_subfolder_validator_is_isolated(tmp_path):
    """A forbidden import in a subfolder validator names its full path and fails."""
    validator = VALIDATOR.replace("helpers.text_clean", "helpers.integration.text_clean").replace(
        "from ..helpers", "import subprocess\nfrom ..helpers")
    root = _project(tmp_path, TOOL + "  validators: [integration/spot_check]\n",
                    {".lekalo14/helpers/integration/text_clean.py": HELPER,
                     ".lekalo14/validators/integration/spot_check.py": validator},
                    {"tools/x.py": '"""Search: x\n"""\n'})
    errors = lekalo14_check(root)
    assert any(".lekalo14/validators/integration/spot_check.py" in str(error)
               and "subprocess" in str(error) for error in errors), errors


def test_moving_helper_into_a_folder_keeps_rules_and_code(tmp_path):
    """Moving a helper with the same text and updating its import keeps rules and code."""
    root = _project(tmp_path, TOOL + "  validators: [spot_check]\n",
                    {".lekalo14/helpers/text_clean.py": HELPER,
                     ".lekalo14/validators/spot_check.py": VALIDATOR},
                    {"tools/x.py": '"""Search: x\n"""\n'}, commit=True)
    first = ratchet_result(root, "HEAD")
    (root / ".lekalo14/helpers/integration").mkdir()
    (root / ".lekalo14/helpers/text_clean.py").rename(
        root / ".lekalo14/helpers/integration/text_clean.py")
    validator = root / ".lekalo14/validators/spot_check.py"
    validator.write_text(validator.read_text().replace(
        "helpers.text_clean", "helpers.integration.text_clean"))
    result = ratchet_result(root, "HEAD")
    assert result.losses == [] and result.added == 0, result.losses
    assert result.code == first.code
    assert main(["check", "--base", "HEAD", str(root)]) == 0


def test_moved_and_changed_helper_is_a_text_change_loss(tmp_path):
    """Moving a helper and changing its text is the usual text-changed loss."""
    root = _project(tmp_path, TOOL + "  validators: [spot_check]\n",
                    {".lekalo14/helpers/text_clean.py": HELPER,
                     ".lekalo14/validators/spot_check.py": VALIDATOR},
                    {"tools/x.py": '"""Search: x\n"""\n'}, commit=True)
    first = ratchet_result(root, "HEAD")
    (root / ".lekalo14/helpers/integration").mkdir()
    helper = root / ".lekalo14/helpers/integration/text_clean.py"
    helper.write_text(HELPER.replace("return text.strip()", "return text"))
    (root / ".lekalo14/helpers/text_clean.py").unlink()
    validator = root / ".lekalo14/validators/spot_check.py"
    validator.write_text(validator.read_text().replace(
        "helpers.text_clean", "helpers.integration.text_clean"))
    result = ratchet_result(root, "HEAD")
    assert any("text changed" in loss.detail for loss in result.losses), result.losses
    assert any("integration/text_clean" in loss.detail for loss in result.losses), result.losses
    assert result.code != first.code


def _project(tmp_path, patterns, extra, files, commit=False):
    """A project with the given description, code files and files."""
    root = tmp_path / "proj"
    root.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    for rel, text in extra.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    folder = root / ".lekalo14"
    folder.mkdir(exist_ok=True)
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(patterns)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "base"], cwd=root, check=True)
    return root
