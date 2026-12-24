"""One way to start: the command lekalo14, never python -m lekalo14."""
import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def test_docs_name_only_the_command_except_the_explanation():
    """No -m lekalo14 in README, guide, contract or attacks but the one sentence."""
    found = []
    for rel in ("README.md", "docs/guide.md", "docs/contract.md", "docs/attacks.md"):
        text = (REPO / rel).read_text(encoding="utf-8")
        for match in re.finditer(r"-m lekalo14", text):
            found.append((rel, text[:match.start()].count("\n") + 1))
    assert len(found) == 1 and found[0][0] == "docs/attacks.md", found


def _project(tmp_path, project_text="format: 1\n", extra=None):
    """A git project with one place-only pattern owning app.py."""
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    (root / "app.py").write_text("# app\n")
    folder = root / ".lekalo14"
    folder.mkdir()
    (folder / "project.yaml").write_text(project_text)
    (folder / "patterns.yaml").write_text(
        'other:\n  description: A note.\n  files: "app.py"\n')
    for name, text in (extra or {}).items():
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    return root


def test_folder_named_lekalo14_is_a_phase_one_error(tmp_path):
    """A project folder named lekalo14 that is not the running package is an error."""
    import lekalo14 as package
    from lekalo14 import lekalo14_check
    root = _project(tmp_path)
    (root / "lekalo14").mkdir()
    (root / "lekalo14" / "__init__.py").write_text("")
    assert (Path(package.__file__).resolve().parent) != (root / "lekalo14").resolve()
    assert ("lekalo14/:1  lekalo14: expected a folder of the project stands in place of "
            "the installed lekalo14. Fix: rename or remove it, and start the check by "
            "the command lekalo14" in lekalo14_check(root))


def test_file_named_lekalo14_py_is_a_phase_one_error(tmp_path):
    """A project file named lekalo14.py is a phase-one error too."""
    from lekalo14 import lekalo14_check
    root = _project(tmp_path)
    (root / "lekalo14.py").write_text("")
    assert ("lekalo14.py:1  lekalo14: expected a file of the project stands in place of "
            "the installed lekalo14. Fix: rename or remove it, and start the check by "
            "the command lekalo14" in lekalo14_check(root))


def test_symlink_named_lekalo14_is_a_phase_one_error(tmp_path):
    """A symlink named lekalo14 counts, even when git never saw it."""
    from lekalo14 import lekalo14_check
    root = _project(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (root / "lekalo14").symlink_to(outside, target_is_directory=True)
    assert any(error.startswith("lekalo14/:1  lekalo14:") for error in lekalo14_check(root))


def test_symlink_to_the_running_package_is_not_an_error(tmp_path):
    """A symlink resolving to the running package is the package, not a shadow."""
    import lekalo14 as package
    from lekalo14 import lekalo14_check
    root = _project(tmp_path)
    (root / "lekalo14").symlink_to(Path(package.__file__).resolve().parent,
                                   target_is_directory=True)
    assert not any(error.startswith("lekalo14/:1") for error in lekalo14_check(root))


def test_ignore_and_debt_do_not_remove_the_shadow_error(tmp_path):
    """No ignore, debt or consent removes the phase-one error."""
    from lekalo14 import lekalo14_check
    root = _project(tmp_path,
                    project_text="format: 1\nignore:\n  files: [lekalo14/**]\n"
                                 "  description: ignored\n",
                    extra={"debt.yaml": "lekalo14/:\n  lekalo14: shadow\n"})
    (root / "lekalo14").mkdir()
    assert any(error.startswith("lekalo14/:1  lekalo14:") for error in lekalo14_check(root))


def test_python_m_answers_no_module(tmp_path):
    """python -m lekalo14 from a project answers No module named lekalo14.__main__."""
    run = subprocess.run([sys.executable, "-m", "lekalo14", "check", str(tmp_path)],
                         cwd=str(REPO), env={**os.environ, "PYTHONPATH": str(REPO)},
                         capture_output=True, text=True)
    assert run.returncode == 1
    assert "No module named lekalo14.__main__" in run.stderr
