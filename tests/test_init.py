"""init joins a project: reads pages, records the rest as debt, stays green."""
import subprocess

from lekalo14 import lekalo14_check
from lekalo14.cli import main


def build(root):
    """A project with one fault of each kind: read, test, module, link and pattern."""
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    (root / "app").mkdir()
    (root / "docs").mkdir()
    (root / "tests").mkdir()
    for name in "abcdefghij":
        (root / f"app/{name}.py").write_text(f'"""App {name}."""\n')
        page = f"# Page {name}\n\nSee `app/{name}.py`.\n"
        if name == "a":
            page += "\n[bad](missing.md)\n"
        (root / f"docs/{name}.md").write_text(page)
        if name != "j":
            (root / f"app/{name}_test.py").write_text(
                f"import app.{name}\n\ndef test_{name}():\n    assert True\n")
    (root / "app/extra_test.py").write_text("def test_extra():\n    assert True\n")
    (root / "tests/test_check.py").write_text(
        "from lekalo14 import lekalo14_check\n\n"
        "def test_check():\n    assert lekalo14_check('.') == []\n")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "base"], cwd=root, check=True)


def test_init_is_green_and_a_new_fault_of_each_kind_fails(tmp_path):
    """After init soft is green; a new read, test, module, link or pattern fault is an error."""
    cases = [
        ("read", "app", "b.py", '"""App b."""\nVALUE = 1\n', "page read"),
        ("test", "app", "k.py", '"""App k."""\n', "-> test"),
        ("module", "app", "extra2_test.py", "def test_extra2():\n    assert True\n",
         "-> tests"),
        ("link", "docs", "a.md", None, "other-missing.md"),
        ("pattern", ".", "stray.py", "x = 1\n", "one pattern"),
    ]
    for label, folder, name, text, expected in cases:
        root = tmp_path / label
        build(root)
        assert main(["init", str(root)]) == 0
        assert main(["check", "--profile", "soft", str(root)]) == 0, label
        target = root / folder / name if folder != "." else root / name
        if text is None:
            target.write_text(target.read_text() + "\n[bad2](other-missing.md)\n")
        else:
            target.write_text(text)
        errors = lekalo14_check(root)
        assert any(expected in error for error in errors), (label, errors)


def test_init_records_a_page_shared_by_several_files_once_in_read(tmp_path):
    """A page read against several files is recorded as read, not left as debt."""
    import yaml
    root = tmp_path / "shared"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    (root / "tools").mkdir()
    (root / "docs").mkdir()
    for number in range(10):
        name = f"tool{number}"
        (root / f"tools/{name}.py").write_text(
            f'"""Search: thing\nDocumentation: shared\n"""\nVALUE = {number}\n')
    (root / "docs/shared.md").write_text(
        "# shared\n\n" + "\n".join(f"See `tools/tool{number}.py`." for number in range(10)) + "\n")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "base"], cwd=root, check=True)
    assert main(["init", str(root)]) == 0
    debt_path = root / ".lekalo14" / "debt.yaml"
    debt = yaml.safe_load(debt_path.read_text()) if debt_path.exists() else {}
    assert not any("-> doc" in name for entries in debt.values() for name in entries), debt
    read = yaml.safe_load((root / ".lekalo14" / "read.yaml").read_text())
    assert "docs/shared.md" in read
    assert not any("the page read" in error for error in lekalo14_check(root))
