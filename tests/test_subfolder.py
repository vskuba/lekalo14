"""Projects in subfolders of one git repository: each keeps its own lock."""
import subprocess
import warnings

from lekalo14 import lekalo14_check
from lekalo14.cli import main
from lekalo14.ratchet import ratchet_result

BASE = """tool:
  description: Tools.
  files: "tools/{name}.py"
  comment:
    contain: "Search: *"
"""

SOFTENED = """tool:
  description: Tools.
  files: "tools/{name}.py"
"""


def commit(repo, message):
    """Commit everything in the repository with a throwaway identity."""
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", message], cwd=repo, check=True)


def _subproject(repo, name):
    """One committed project in a subfolder, with its own .lekalo14."""
    root = repo / name
    (root / "tools").mkdir(parents=True)
    (root / "tools/x.py").write_text('"""Search: x\n"""\n')
    folder = root / ".lekalo14"
    folder.mkdir()
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(BASE)
    return root


def monorepo(tmp_path):
    """A repository with two projects in subfolders, each with .lekalo14."""
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=repo, check=True)
    alpha = _subproject(repo, "alpha")
    beta = _subproject(repo, "beta")
    (repo / "root.txt").write_text("shared\n")
    commit(repo, "base")
    return repo, alpha, beta


def warning_of(root):
    """Run the check API and return the warning text it emitted."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        lekalo14_check(root)
    return "\n".join(str(item.message) for item in caught)


def test_rule_removed_in_alpha_is_lost_only_in_alpha(tmp_path):
    """A rule removed in alpha is LOST in alpha and nothing is lost in beta."""
    _repo, alpha, beta = monorepo(tmp_path)
    (alpha / ".lekalo14/patterns.yaml").write_text(SOFTENED)
    result = ratchet_result(alpha)
    assert result.ref is not None and result.status == "lost"
    assert any("Search: *" in loss.detail for loss in result.losses), result.losses
    other = ratchet_result(beta)
    assert other.status == "ok" and other.losses == []
    assert "Search: *" in warning_of(alpha)


def test_rule_removed_in_beta_does_not_touch_alpha(tmp_path):
    """A rule removed in beta leaves alpha's lock untouched."""
    _repo, alpha, beta = monorepo(tmp_path)
    (beta / ".lekalo14/patterns.yaml").write_text(SOFTENED)
    assert any("Search: *" in loss.detail for loss in ratchet_result(beta).losses)
    assert ratchet_result(alpha).losses == []


def test_unchanged_subfolders_compare_with_no_loss(tmp_path):
    """Nothing changed: both subfolders compare with the base and lose nothing."""
    _repo, alpha, beta = monorepo(tmp_path)
    for root in (alpha, beta):
        result = ratchet_result(root)
        assert result.ref is not None
        assert result.status == "ok" and result.losses == [], result


def test_base_ref_in_subfolder(tmp_path, capsys):
    """--base HEAD compares a subfolder project with its own earlier tree."""
    _repo, alpha, _beta = monorepo(tmp_path)
    (alpha / ".lekalo14/patterns.yaml").write_text(SOFTENED)
    result = ratchet_result(alpha, "HEAD")
    assert any("Search: *" in loss.detail for loss in result.losses), result.losses
    assert main(["check", "--base", "HEAD", str(alpha)]) == 1
    assert "Search: *" in capsys.readouterr().out


def test_uncommitted_lekalo14_change_in_subfolder(tmp_path):
    """An uncommitted .lekalo14 change in a subfolder compares with HEAD."""
    repo, alpha, _beta = monorepo(tmp_path)
    (alpha / ".lekalo14/patterns.yaml").write_text(SOFTENED)
    result = ratchet_result(alpha)
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True,
                          capture_output=True, text=True).stdout.strip()
    assert result.status == "lost" and result.resolved == head
    assert any("Search: *" in loss.detail for loss in result.losses), result.losses


def test_branch_in_subfolder_compares_with_master(tmp_path):
    """On a branch, a subfolder project is compared with local master."""
    repo, alpha, _beta = monorepo(tmp_path)
    subprocess.run(["git", "checkout", "-q", "-b", "feature"], cwd=repo, check=True)
    (alpha / ".lekalo14/patterns.yaml").write_text(SOFTENED)
    commit(repo, "soften")
    result = ratchet_result(alpha)
    assert result.status == "lost"
    assert any("Search: *" in loss.detail for loss in result.losses), result.losses


def test_rule_moved_within_alpha_is_no_loss(tmp_path):
    """A rule moved from patterns.yaml to patterns/ inside alpha loses nothing."""
    _repo, alpha, beta = monorepo(tmp_path)
    (alpha / ".lekalo14/patterns.yaml").unlink()
    moved = alpha / ".lekalo14/patterns"
    moved.mkdir()
    (moved / "moved.yaml").write_text(BASE)
    result = ratchet_result(alpha, "HEAD")
    assert result.losses == [], result.losses
    assert ratchet_result(beta, "HEAD").losses == []


def test_lost_lines_name_files_relative_to_the_project(tmp_path, capsys):
    """LOST lines in a subfolder name files as for a project at the root."""
    _repo, alpha, _beta = monorepo(tmp_path)
    (alpha / ".lekalo14/patterns.yaml").write_text(SOFTENED)
    assert main(["check", "--base", "HEAD", str(alpha)]) == 1
    out = capsys.readouterr().out
    assert "LOST" in out
    assert "tools/x.py" in out
    assert "alpha/tools/x.py" not in out
    assert "alpha/.lekalo14" not in out


def test_consent_code_accepted_in_subfolder(tmp_path, capsys, monkeypatch):
    """The permission code of a subfolder loss passes the check."""
    _repo, alpha, _beta = monorepo(tmp_path)
    (alpha / ".lekalo14/patterns.yaml").write_text(SOFTENED)
    code = ratchet_result(alpha, "HEAD").code
    assert code
    monkeypatch.setenv("LEKALO14_CONSENT", code)
    assert main(["check", "--base", "HEAD", str(alpha)]) == 0
    assert "with the permission code" in capsys.readouterr().out


def test_folder_without_git_stays_no_history(tmp_path):
    """A folder with no git at all stays as before: no earlier rules."""
    root = tmp_path / "proj"
    (root / "tools").mkdir(parents=True)
    (root / "tools/x.py").write_text('"""Search: x\n"""\n')
    folder = root / ".lekalo14"
    folder.mkdir()
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(BASE)
    assert ratchet_result(root).status == "no-history"


def test_folder_in_foreign_repo_without_own_history_stays_no_history(tmp_path):
    """A folder inside a repository whose own files git does not know stays silent."""
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=repo, check=True)
    (repo / "root.txt").write_text("shared\n")
    commit(repo, "base")
    alpha = repo / "alpha"
    (alpha / "tools").mkdir(parents=True)
    (alpha / "tools/x.py").write_text('"""Search: x\n"""\n')
    folder = alpha / ".lekalo14"
    folder.mkdir()
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(BASE)
    # Untracked but listed: compared with HEAD, which has no .lekalo14 yet.
    assert ratchet_result(alpha).status == "first"
    (repo / ".gitignore").write_text("alpha/\n")
    commit(repo, "ignore alpha")
    # Ignored and never in history: no earlier rules at all.
    assert ratchet_result(alpha).status == "no-history"
