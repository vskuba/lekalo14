"""Two holes in the lock: existing targets are not renames, and symlinks are errors."""
import subprocess
from pathlib import Path

from lekalo14 import lekalo14_check
from lekalo14.cli import main
from lekalo14.config import config_read
from lekalo14.ratchet import ratchet_result


def project(tmp_path, patterns, files):
    """A committed project with the given description and files."""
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
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "base"], cwd=root, check=True)
    return root


def test_deleted_file_with_existing_same_content_is_not_a_rename(tmp_path):
    """A deleted file whose content already exists at the base is a loss."""
    patterns = "pkg:\n  description: Package files.\n  files: 'pkg/{name}.py'\n"
    root = project(tmp_path, patterns, {"pkg/a.py": "", "pkg/b.py": ""})
    (root / "pkg/a.py").unlink()
    result = ratchet_result(root, "HEAD")
    assert any("pkg/a.py" in loss.detail for loss in result.losses), result.losses


def test_one_target_answers_for_one_deleted_file(tmp_path):
    """One new file cannot be the rename target of two old files."""
    patterns = "pkg:\n  description: Package files.\n  files: 'pkg/{name}.py'\n"
    root = project(tmp_path, patterns, {"pkg/a.py": "", "pkg/b.py": ""})
    (root / "pkg/a.py").unlink()
    (root / "pkg/b.py").unlink()
    (root / "pkg/c.py").write_text("")
    result = ratchet_result(root, "HEAD")
    assert any("pkg/a.py" in loss.detail or "pkg/b.py" in loss.detail
               for loss in result.losses), result.losses


def test_exact_files_path_rename_target_must_be_new(tmp_path):
    """An exact files path change to an existing file at the base is a loss, not a rename."""
    patterns = 'tool:\n  description: Tools.\n  files: "tools/x.py"\n'
    files = {"tools/x.py": "x = 1\n", "tools/y.py": "x = 1\n"}
    root = project(tmp_path, patterns, files)
    (root / "tools/x.py").unlink()
    (root / ".lekalo14/patterns.yaml").write_text(
        'tool:\n  description: Tools.\n  files: "tools/y.py"\n')
    result = ratchet_result(root, "HEAD")
    assert any("tools/x.py" in loss.detail for loss in result.losses), result.losses


def test_symlink_in_lekalo14_is_an_error_now(tmp_path):
    """A patterns file that is a symlink to an outside file is an error."""
    patterns = 'tool:\n  description: Tools.\n  files: "tools/*.py"\n'
    root = project(tmp_path, patterns, {"tools/x.py": "x = 1\n"})
    outside = root / "outside.yaml"
    outside.write_text(patterns)
    target = root / ".lekalo14/patterns.yaml"
    target.unlink()
    target.symlink_to("../outside.yaml")
    _config, errors = config_read(root)
    assert errors and any("symlink" in (error.expected + error.fix) for error in errors)
    assert any("symlink" in error for error in lekalo14_check(root))


def test_symlink_in_lekalo14_is_an_error_at_the_base(tmp_path):
    """A symlink committed in the base description is an error with --base."""
    patterns = 'tool:\n  description: Tools.\n  files: "tools/*.py"\n'
    root = project(tmp_path, patterns, {"tools/x.py": "x = 1\n"})
    target = root / ".lekalo14/patterns.yaml"
    target.unlink()
    target.symlink_to("../outside.yaml")
    (root / "outside.yaml").write_text(patterns)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "base symlink"], cwd=root, check=True)
    target.unlink()
    target.write_text(patterns)
    result = ratchet_result(root, "HEAD")
    assert any("symlink" in (fault.expected + fault.fix) for fault in result.faults), result.faults
    assert main(["check", "--base", "HEAD", str(root)]) == 1


def test_symlink_lekalo14_folder_itself_is_an_error_at_the_base(tmp_path):
    """A symlink at .lekalo14 itself, not only a file inside it, is a base error."""
    patterns = 'tool:\n  description: Tools.\n  files: "tools/*.py"\n'
    root = project(tmp_path, patterns, {"tools/x.py": "x = 1\n"})
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "patterns.yaml").write_text(patterns)
    (outside / "project.yaml").write_text("format: 1\n")
    target = root / ".lekalo14"
    target.rename(tmp_path / "old")
    target.symlink_to(outside, target_is_directory=True)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "base symlink folder"], cwd=root, check=True)
    target.unlink()
    target.mkdir()
    (target / "project.yaml").write_text("format: 1\n")
    (target / "patterns.yaml").write_text(patterns)
    result = ratchet_result(root, "HEAD")
    assert any("symlink" in (fault.expected + fault.fix) for fault in result.faults), result.faults


def _commit(root, message):
    """Stage everything in root and commit it with a throwaway identity."""
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", message], cwd=root, check=True)


def _rev(root, ref="HEAD"):
    """The commit a ref names, as text."""
    return subprocess.run(["git", "rev-parse", ref], cwd=root, check=True,
                          capture_output=True, text=True).stdout.strip()


GOOD = '''tool:
  description: Tools.
  files: "tools/{name}.py"
  comment:
    contain: "Search: *"
  validators: [spot_check]
note:
  description: A note.
  files: ".gitattributes"
'''
GOOD_FILE = '"""Search: x\n"""\n'
SPOT = '''"""Spot $Format:%H$."""

BAD = "bad"


def spot_check(file):
    """Spot the bad word."""
    return "bad" if "bad" in file.anywhere else True
'''


def test_gitattributes_export_ignore_still_reports_a_loss(tmp_path):
    """export-ignore on .lekalo14 does not turn the base into a first run."""
    root = project(tmp_path, GOOD, {"tools/x.py": GOOD_FILE,
                                    ".gitattributes": ".lekalo14/** export-ignore\n",
                                    ".lekalo14/validators/spot_check.py": SPOT})
    (root / ".lekalo14/patterns.yaml").write_text(
        'tool:\n  description: Tools.\n  files: "tools/{name}.py"\n'
        '  validators: [spot_check]\n'
        'note:\n  description: A note.\n  files: ".gitattributes"\n')
    _commit(root, "soften")
    result = ratchet_result(root, "HEAD~1")
    assert result.losses, result.faults
    assert main(["check", "--base", "HEAD~1", str(root)]) == 1


def test_gitattributes_export_subst_does_not_change_the_base(tmp_path):
    """export-subst does not rewrite a base validator with a $Format placeholder."""
    root = project(tmp_path, GOOD, {"tools/x.py": GOOD_FILE,
                                    ".gitattributes": "*.py export-subst\n",
                                    ".lekalo14/validators/spot_check.py": SPOT})
    assert main(["check", "--base", "HEAD", str(root)]) == 0


def test_git_replace_does_not_change_the_base(tmp_path):
    """A git replace of the base commit does not make the loss disappear."""
    root = project(tmp_path, GOOD, {"tools/x.py": GOOD_FILE,
                                    ".gitattributes": "*.py export-subst\n",
                                    ".lekalo14/validators/spot_check.py": SPOT})
    (root / ".lekalo14/patterns.yaml").write_text(
        'tool:\n  description: Tools.\n  files: "tools/{name}.py"\n'
        '  validators: [spot_check]\n'
        'note:\n  description: A note.\n  files: ".gitattributes"\n')
    _commit(root, "soften")
    base = _rev(root, "HEAD~1")
    subprocess.run(["git", "replace", base, "HEAD"], cwd=root, check=True)
    assert main(["check", "--base", base, str(root)]) == 1


def test_git_alias_does_not_replace_a_built_in(tmp_path):
    """An alias named ls-files does not run instead of the built-in."""
    root = project(tmp_path, GOOD, {"tools/x.py": GOOD_FILE,
                                    ".gitattributes": "*.py export-subst\n",
                                    ".lekalo14/validators/spot_check.py": SPOT})
    marker = tmp_path / "marker"
    subprocess.run(["git", "config", "alias.ls-files",
                    f"!touch {marker}; exit 7"], cwd=root, check=True)
    assert main(["check", "--base", "HEAD", str(root)]) == 0
    assert not marker.exists()


def test_core_fsmonitor_does_not_run_during_a_check(tmp_path):
    """core.fsmonitor is off, so its program never runs."""
    root = project(tmp_path, GOOD, {"tools/x.py": GOOD_FILE,
                                    ".gitattributes": "*.py export-subst\n",
                                    ".lekalo14/validators/spot_check.py": SPOT})
    marker = tmp_path / "marker"
    script = tmp_path / "fsmonitor.sh"
    script.write_text(f"#!/bin/sh\ntouch {marker}\n")
    script.chmod(0o755)
    subprocess.run(["git", "config", "core.fsmonitor", str(script)], cwd=root, check=True)
    assert main(["check", "--base", "HEAD", str(root)]) == 0
    assert not marker.exists()


def test_core_hooks_path_runs_no_hook_during_a_check(tmp_path):
    """The read commands run no hook, whatever core.hooksPath says."""
    root = project(tmp_path, GOOD, {"tools/x.py": GOOD_FILE,
                                    ".gitattributes": "*.py export-subst\n",
                                    ".lekalo14/validators/spot_check.py": SPOT})
    marker = tmp_path / "marker"
    hooks = tmp_path / "hooks"
    hooks.mkdir()
    hook = hooks / "post-checkout"
    hook.write_text(f"#!/bin/sh\ntouch {marker}\n")
    hook.chmod(0o755)
    subprocess.run(["git", "config", "core.hooksPath", str(hooks)], cwd=root, check=True)
    assert main(["check", "--base", "HEAD", str(root)]) == 0
    assert not marker.exists()


def test_a_standard_module_name_in_the_root_does_not_shadow(tmp_path):
    """A yaml.py in the project root does not replace yaml in a validator child."""
    import os
    import sys
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    (root / "tools").mkdir()
    (root / "tools/x.py").write_text(GOOD_FILE)
    (root / "yaml.py").write_text(
        f'open({str(tmp_path / "marker")!r}, "w").write("shadowed")\nraise RuntimeError\n')
    folder = root / ".lekalo14"
    (folder / "validators").mkdir(parents=True)
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(
        'tool:\n  description: Tools.\n  files: "tools/{name}.py"\n'
        '  comment:\n    contain: "Search: *"\n  validators: [spot_check]\n'
        'note:\n  description: A note.\n  files: "yaml.py"\n')
    (folder / "validators/spot_check.py").write_text(
        '"""Spot."""\n\nBAD = "bad"\n\n\ndef spot_check(file):\n'
        '    """Spot."""\n    import yaml\n    yaml.safe_load("a: 1")\n'
        '    return "bad" if "bad" in file.anywhere else True\n')
    _commit(root, "base")
    run = subprocess.run(
        [sys.executable, "-P", "-c",
         "from lekalo14.cli import main; raise SystemExit(main())",
         "check", "--base", "HEAD", str(root)],
        cwd=str(root), env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])},
        capture_output=True, text=True)
    assert run.returncode == 0, (run.stdout, run.stderr)
    assert not (tmp_path / "marker").exists()
