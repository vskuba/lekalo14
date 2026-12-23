"""The ratchet: checks never go away without a word."""
import subprocess

from lekalo14 import lekalo14_check
from lekalo14.cli import main
from lekalo14.ratchet import list_checks, ratchet, summary

BASE = """tool:
  type: code
  why: Tools.
  files: "tools/{name}.py"
  docstring: "Search: *"
  test: none, no tests yet
  doc: none, no page yet
  uses: []
"""


def project(tmp_path, patterns=BASE, files=None):
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    for name, text in (files or {"tools/x.py": '"""Search: x\n"""\n'}).items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    folder = root / ".lekalo14"
    folder.mkdir(exist_ok=True)
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(patterns)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base"],
                   cwd=root, check=True)
    return root


def rewrite(root, patterns):
    root.joinpath(".lekalo14/patterns.yaml").write_text(patterns)


def test_ratchet_names_a_deleted_rule(tmp_path):
    """Attack 5: delete a rule and the ratchet names it."""
    root = project(tmp_path)
    rewrite(root, "tool:\n  type: free\n  why: Tools.\n  files: 'tools/{name}.py'\n")
    assert any("docstring" in e or "type test" in e for e in lekalo14_check(root))


def test_ratchet_loosen_line_and_advice(tmp_path):
    """Loosen a line to `*` or turn it into advice and the ratchet names it."""
    root = project(tmp_path)
    rewrite(root, BASE.replace('docstring: "Search: *"',
                               'docstring: "*"\n  advice: true'))
    assert any("docstring" in e for e in lekalo14_check(root))
    rewrite(root, BASE.replace('docstring: "Search: *"', 'advice:\n    docstring: "Search: *"'))
    assert any("docstring" in e for e in lekalo14_check(root))


def test_ratchet_summary_counts_sets_not_lengths(tmp_path):
    """Attack 17: twenty easy checks do not hide one lost check."""
    root = project(tmp_path)
    added = "\n".join(
        f"easy{i}:\n  type: free\n  why: Easy.\n  files: 'easy{i}/**'\n" for i in range(20))
    rewrite(root, "tool:\n  type: free\n  why: Tools.\n  files: 'tools/{name}.py'\n" + added)
    line = summary(root, "HEAD")
    assert "20 added" in line or "added" in line
    assert any("docstring" in e for e in lekalo14_check(root))


def test_ratchet_allowed_yaml_permits_one(tmp_path):
    """allowed.yaml permits exactly the checks it names."""
    root = project(tmp_path)
    rewrite(root, "tool:\n  type: free\n  why: Tools.\n  files: 'tools/{name}.py'\n")
    root.joinpath(".lekalo14/allowed.yaml").write_text(
        'tools/x.py:\n  "docstring:Search: *": on purpose\n')
    assert not any("docstring" in e for e in lekalo14_check(root))
    assert any("type test" in e or "owner" in e for e in lekalo14_check(root))


def test_ratchet_no_history_is_soft(tmp_path):
    """No git history: advice in soft, an error in strict."""
    root = tmp_path / "proj2"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    (root / "tools").mkdir()
    (root / "tools/x.py").write_text('"""Search: x\n"""\n')
    folder = root / ".lekalo14"
    folder.mkdir()
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(BASE)
    assert lekalo14_check(root) == []
    assert any("history" in e for e in lekalo14_check(root, profile="strict"))


def test_check_allow_prints_and_refuses_without_terminal(tmp_path, capsys):
    """`--allow` prints the lost checks and refuses without a terminal."""
    root = project(tmp_path)
    rewrite(root, "tool:\n  type: free\n  why: Tools.\n  files: 'tools/{name}.py'\n")
    assert main(["check", "--allow", "on purpose", "--base", "HEAD", str(root)]) == 0
    out = capsys.readouterr().out
    assert "docstring" in out and "no terminal" in out


def test_list_checks_excludes_debt_and_free(tmp_path):
    """The check list is ownership, lines, links and fields only."""
    from lekalo14.config import config_read
    root = project(tmp_path)
    config, errors = config_read(root)
    assert errors == []
    checks = list_checks(config, ["tools/x.py"])
    assert ("tools/x.py", "owner tool") in checks
    assert ("tools/x.py", "docstring:Search: *") in checks
    assert not any("free" in req for _f, req in checks)
