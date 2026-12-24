"""init joins a project: proposes patterns and lines, records the rest as debt, stays green."""
import subprocess

from lekalo14 import lekalo14_check
from lekalo14.cli import main


def build(root, missing=None):
    """A project with ten app files, one of which may miss the Search line."""
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    (root / "app").mkdir()
    for name in "abcdefghij":
        text = '"""App."""\n' if name == missing else f'"""Search: app {name}."""\n'
        (root / f"app/{name}.py").write_text(text)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "base"], cwd=root, check=True)


def test_init_is_green_and_a_new_fault_fails(tmp_path):
    """After init soft is green; a new missing line or unowned file is an error."""
    root = tmp_path / "green"
    build(root)
    assert main(["init", str(root)]) == 0
    assert main(["check", "--profile", "soft", str(root)]) == 0
    (root / "app/k.py").write_text('"""App."""\n')
    assert any("Search: *" in error for error in lekalo14_check(root))
    (root / "stray.py").write_text("x = 1\n")
    assert any("expected a pattern" in error for error in lekalo14_check(root))


def test_init_debt_has_exactly_the_built_faults(tmp_path):
    """After init the debt holds the missing line by its exact text and nothing else."""
    import yaml
    root = tmp_path / "exact"
    build(root, missing="j")
    assert main(["init", str(root)]) == 0
    debt = yaml.safe_load((root / ".lekalo14" / "debt.yaml").read_text())
    assert debt == {"app/j.py": {"Search: *": "Search: *"}}


def test_a_five_file_project_has_no_debt_and_is_clean_in_strict(tmp_path):
    """A five-file project starts with no debt and has no strict fault once TODO is answered."""
    import yaml
    root = tmp_path / "five"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    (root / "app").mkdir()
    for number, name in enumerate("abcde"):
        (root / f"app/{name}.py").write_text(f'"""Search: app {number}."""\n')
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "base"], cwd=root, check=True)
    assert main(["init", str(root)]) == 0
    debt_path = root / ".lekalo14" / "debt.yaml"
    assert not debt_path.exists() or yaml.safe_load(debt_path.read_text()) == {}
    assert main(["check", "--profile", "soft", str(root)]) == 0
    patterns = root / ".lekalo14" / "patterns.yaml"
    text = patterns.read_text().replace("description: TODO", "description: One file for each name.")
    patterns.write_text(text)
    assert "TODO" not in text
    assert main(["check", "--profile", "strict", str(root)]) == 0


def test_init_writes_only_the_folder(tmp_path):
    """Init writes .lekalo14 and names lekalo14 check as the next step, not pytest."""
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    (root / "app.py").write_text('"""App."""\n')
    out = []
    import io, contextlib
    with contextlib.redirect_stdout(io.StringIO()) as buf:
        assert main(["init", str(root)]) == 0
    out = buf.getvalue()
    assert (root / ".lekalo14/project.yaml").is_file()
    assert not (root / "tests/test_lekalo14.py").exists()
    assert "lekalo14 check" in out and "pytest" not in out

def test_init_puts_a_deep_leftover_in_other(tmp_path):
    """A nested file that fits nowhere gets the other pattern after init."""
    root = tmp_path / "leftover"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    (root / ".agents").mkdir()
    (root / ".agents/.gitignore").write_text(".venv/\n")
    assert main(["init", str(root)]) == 0
    text = (root / ".lekalo14" / "patterns.yaml").read_text()
    assert "other:" in text and ".agents/.gitignore" in text
    assert not any(error.startswith(".agents/.gitignore")
                   for error in lekalo14_check(root))
    assert main(["check", "--profile", "soft", str(root)]) == 0


def test_init_leaves_an_existing_debt_file_alone(tmp_path):
    """init never changes an existing debt.yaml, and says it left it alone."""
    import contextlib
    import io
    root = tmp_path / "existing"
    build(root, missing="j")
    folder = root / ".lekalo14"
    folder.mkdir()
    debt = folder / "debt.yaml"
    before = "# mine\nkeep.py:\n  'x': 'y'\n"
    debt.write_text(before)
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = main(["init", str(root)])
    assert code == 0
    assert debt.read_text() == before
    assert "left alone: .lekalo14/debt.yaml" in out.getvalue()


def test_init_outside_git_stops_and_writes_nothing(tmp_path):
    """init outside a git repository says so and writes nothing."""
    import contextlib
    import io
    root = tmp_path / "nogit"
    root.mkdir()
    (root / "app.py").write_text('"""App."""\n')
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = main(["init", str(root)])
    assert code == 1
    assert not (root / ".lekalo14").exists()
    assert "git repository" in out.getvalue()
