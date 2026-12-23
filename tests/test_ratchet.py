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
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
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
    assert "person" in out and "nothing was written" in out
    assert "add the allowed lines" not in out
    assert not (root / ".lekalo14" / "allowed.yaml").exists()


def commit(root, message):
    """Commit everything in a temporary repository with a throwaway identity."""
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", message], cwd=root, check=True)


def remote_of(tmp_path):
    """A local bare remote, no network."""
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    return remote


def test_softening_on_new_branch_without_upstream(tmp_path):
    """A soften committed on a branch without upstream is compared with local master."""
    root = project(tmp_path)
    subprocess.run(["git", "checkout", "-q", "-b", "feature"], cwd=root, check=True)
    rewrite(root, "tool:\n  type: free\n  why: Tools.\n  files: 'tools/{name}.py'\n")
    commit(root, "soften")
    assert any("docstring" in e or "type test" in e for e in lekalo14_check(root))


def test_softening_on_pushed_branch_compares_with_master(tmp_path):
    """The upstream of a working branch is never the base; local master is."""
    root = project(tmp_path)
    subprocess.run(["git", "remote", "add", "origin", str(remote_of(tmp_path))],
                   cwd=root, check=True)
    subprocess.run(["git", "checkout", "-q", "-b", "feature"], cwd=root, check=True)
    rewrite(root, "tool:\n  type: free\n  why: Tools.\n  files: 'tools/{name}.py'\n")
    commit(root, "soften")
    subprocess.run(["git", "push", "-q", "-u", "origin", "feature"], cwd=root, check=True)
    assert any("docstring" in e or "type test" in e for e in lekalo14_check(root))


def test_softening_on_master_with_remote_compares_with_origin(tmp_path):
    """On master with a remote the remote default branch is the base, not HEAD."""
    root = project(tmp_path)
    subprocess.run(["git", "remote", "add", "origin", str(remote_of(tmp_path))],
                   cwd=root, check=True)
    subprocess.run(["git", "push", "-q", "origin", "master"], cwd=root, check=True)
    rewrite(root, "tool:\n  type: free\n  why: Tools.\n  files: 'tools/{name}.py'\n")
    commit(root, "soften")
    assert any("docstring" in e or "type test" in e for e in lekalo14_check(root))


def test_softening_without_any_remote_uses_previous_description(tmp_path):
    """Without remotes or another branch, the commit before the last description change is the base."""
    root = project(tmp_path)
    rewrite(root, "tool:\n  type: free\n  why: Tools.\n  files: 'tools/{name}.py'\n")
    commit(root, "soften")
    assert any("docstring" in e or "type test" in e for e in lekalo14_check(root))


def test_joining_without_description_on_main_is_not_an_error(tmp_path):
    """A main branch with no .lekalo14 yet joins now: nothing to compare, no error."""
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    (root / "README.md").write_text("# project\n")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "base"], cwd=root, check=True)
    subprocess.run(["git", "checkout", "-q", "-b", "feature"], cwd=root, check=True)
    (root / "tools").mkdir()
    (root / "tools/x.py").write_text('"""Search: x\n"""\n')
    folder = root / ".lekalo14"
    folder.mkdir()
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(BASE)
    assert lekalo14_check(root, profile="strict") == []


def test_unreadable_description_on_main_is_an_error_with_reason(tmp_path):
    """A base description that cannot be read is an error with the reason, not no history."""
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    (root / "tools").mkdir()
    (root / "tools/x.py").write_text('"""Search: x\n"""\n')
    folder = root / ".lekalo14"
    folder.mkdir()
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text("tool: [unclosed\n")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "broken base"], cwd=root, check=True)
    subprocess.run(["git", "checkout", "-q", "-b", "feature"], cwd=root, check=True)
    (folder / "patterns.yaml").write_text(BASE)
    errors = lekalo14_check(root)
    assert any("valid YAML" in e for e in errors)
    assert not any("a git history" in e for e in errors)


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
