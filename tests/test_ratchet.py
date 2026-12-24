"""The ratchet: checks never go away without a person's consent."""
import subprocess
import warnings

from lekalo14 import lekalo14_check
from lekalo14.cli import main
from lekalo14.ratchet import consent_code, list_checks, ratchet_result, summary

BASE = """tool:
  description: Tools.
  files: "tools/{name}.py"
  comment:
    contain: "Search: *"
"""


def project(tmp_path, patterns=BASE, files=None):
    """Create a git project with a base commit and return its root."""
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


def test_an_unchanged_tree_with_links_and_a_submodule_loses_nothing(tmp_path, capsys):
    """A committed tree with links and a submodule loses and adds nothing against HEAD."""
    root = project(tmp_path, """tool:
  description: Real files.
  files: "real/*.py"
links:
  description: Root files.
  files: "{name}.py"
folders:
  description: Folder links.
  files: "link{name}"
mod:
  description: Submodule.
  files: "sub"
gitfile:
  description: Git metadata.
  files: ".gitmodules"
""", {"real/a.py": "x = 1\n", "y.py": "y = 1\n"})
    (root / "linkdir").symlink_to("real", target_is_directory=True)
    (root / "dead.py").symlink_to("nowhere")
    (root / "out.py").symlink_to("/outside")
    add_submodule(root, tmp_path)
    commit(root, "links")
    assert main(["check", "--base", "HEAD", str(root)]) == 1
    out = capsys.readouterr().out
    assert "STOPPED  the deploy will not pass: 2 errors in 2 files" in out
    result = ratchet_result(root, "HEAD")
    assert result.losses == [] and result.added == 0


def rewrite(root, patterns):
    """Replace the project patterns without committing."""
    root.joinpath(".lekalo14/patterns.yaml").write_text(patterns)



def warning_of(root, **kwargs):
    """Run the check API and return the warning text it emitted."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        errors = lekalo14_check(root, **kwargs)
    return "\n".join(str(item.message) for item in caught)

def add_submodule(root, tmp_path):
    """Add a committed submodule named sub to the project."""
    source = tmp_path / "subsource"
    source.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=source, check=True)
    (source / "s.py").write_text("x = 1\n")
    subprocess.run(["git", "add", "-A"], cwd=source, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "s"],
                   cwd=source, check=True)
    subprocess.run(["git", "-c", "protocol.file.allow=always", "submodule", "add", "-q",
                    str(source), "sub"], cwd=root, check=True)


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


def test_ratchet_names_a_deleted_rule(tmp_path):
    """Deleting a required line and the ratchet names it."""
    root = project(tmp_path)
    rewrite(root, "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n")
    assert "Search: *" in warning_of(root)


def test_ratchet_names_narrowed_files_and_widened_except(tmp_path):
    """Narrowing files or widening except is a lost check, named by the ratchet."""
    root = project(tmp_path)
    rewrite(root, "tool:\n  description: Tools.\n  files: 'tools/x.py'\n  comment:\n    contain: 'Search: *'\n")
    assert "files" in warning_of(root)
    (tmp_path / "second").mkdir()
    root = project(tmp_path / "second")
    rewrite(root, BASE.replace('  comment:', '  except: "tools/x.py"\n  comment:'))
    assert "except" in warning_of(root)



def test_validator_and_helper_are_opened_once_per_check(tmp_path, monkeypatch):
    """The permission code hashes the text the config already read, without opening again."""
    from pathlib import Path
    patterns = BASE + "  validators: [spot_check]\n"
    validator = '''"""Spot."""

from ..helpers.code_hash import code_hash

BAD = "bad"


def spot_check(file):
    """Spot."""
    return "bad" if code_hash(file.anywhere) == "bad" else True
'''
    helper = '''"""Hash."""


def code_hash(text):
    """Hash."""
    return "bad" if "bad" in text else "other"
'''
    root = project(tmp_path, patterns, {"tools/x.py": '"""Search: x\n"""\n',
                                        ".lekalo14/validators/spot_check.py": validator,
                                        ".lekalo14/helpers/code_hash.py": helper})
    opened = {str(root / ".lekalo14/validators/spot_check.py"): 0,
              str(root / ".lekalo14/helpers/code_hash.py"): 0}
    original = Path.open

    def counting_open(self, *args, **kwargs):
        if str(self) in opened:
            opened[str(self)] += 1
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", counting_open)
    assert main(["check", "--base", "HEAD", str(root)]) == 0
    assert opened == {name: 1 for name in opened}


def test_ratchet_names_a_changed_validator(tmp_path):
    """A validator whose text changed is lost until a person allows it."""
    patterns = BASE + "  validators: [spot_check]\n"
    validator = '''"""Spot."""

BAD = "bad"


def spot_check(file):
    """Spot."""
    return "bad" if "bad" in file.anywhere else True
'''
    root = project(tmp_path, patterns, {"tools/x.py": '"""Search: x\nbad\n"""\n',
                                        ".lekalo14/validators/spot_check.py": validator})
    rewrite(root, patterns)
    root.joinpath(".lekalo14/validators/spot_check.py").write_text(
        validator.replace('return "bad" if "bad" in file.anywhere else True',
                          'return "bad found" if "bad" in file.anywhere else True'))
    assert "validator spot" in warning_of(root)


def test_ratchet_adding_a_bad_sample_is_not_a_loss(tmp_path):
    """Adding a BAD sample while the rest of the validator is the same is no loss."""
    patterns = BASE + "  validators: [spot_check]\n"
    validator = '''"""Spot."""

BAD = ["bad"]


def spot_check(file):
    """Spot."""
    return "bad" if "bad" in file.anywhere or "worse" in file.anywhere else True
'''
    root = project(tmp_path, patterns, {"tools/x.py": '"""Search: x\n"""\n',
                                        ".lekalo14/validators/spot_check.py": validator})
    rewrite(root, patterns)
    root.joinpath(".lekalo14/validators/spot_check.py").write_text(
        validator.replace('BAD = ["bad"]', 'BAD = ["bad", "worse"]'))
    assert ratchet_result(root, "HEAD").losses == []


def test_ratchet_removing_or_changing_a_bad_sample_is_a_loss(tmp_path):
    """Removing or changing a BAD sample is a loss, even with the rest unchanged."""
    patterns = BASE + "  validators: [spot_check]\n"
    validator = '''"""Spot."""

BAD = ["bad"]


def spot_check(file):
    """Spot."""
    return "bad" if "bad" in file.anywhere or "worse" in file.anywhere else True
'''
    root = project(tmp_path, patterns, {"tools/x.py": '"""Search: x\n"""\n',
                                        ".lekalo14/validators/spot_check.py": validator})
    rewrite(root, patterns)
    root.joinpath(".lekalo14/validators/spot_check.py").write_text(
        validator.replace('BAD = ["bad"]', 'BAD = ["worse"]'))
    assert any("validator spot" in loss.detail
               for loss in ratchet_result(root, "HEAD").losses)


def test_ratchet_names_a_changed_helper(tmp_path):
    """A helper whose text changed is a loss, just like a validator."""
    patterns = BASE + "  validators: [spot_check]\n"
    validator = '''"""Spot."""

from ..helpers.code_hash import code_hash

BAD = "bad"


def spot_check(file):
    """Spot."""
    return "bad" if code_hash(file.text) == "bad" else True
'''
    helper = '''"""Hash."""


def code_hash(text):
    """Hash."""
    return "bad" if text else "other"
'''
    root = project(tmp_path, patterns, {"tools/x.py": '"""Search: x\n"""\n',
                                        ".lekalo14/validators/spot_check.py": validator,
                                        ".lekalo14/helpers/code_hash.py": helper})
    root.joinpath(".lekalo14/helpers/code_hash.py").write_text(helper.replace('"other"', '"other2"'))
    assert "helper code_hash" in warning_of(root)


def test_ratchet_names_a_new_exception_and_debt(tmp_path):
    """A new exception or grown debt is a softening, named by the ratchet."""
    root = project(tmp_path)
    root.joinpath(".lekalo14/exceptions.yaml").write_text(
        'tools/x.py:\n  "Search: *": old\n')
    assert "exception tools/x.py: Search: *" in warning_of(root)
    root.joinpath(".lekalo14/exceptions.yaml").unlink()
    root.joinpath(".lekalo14/debt.yaml").write_text(
        'tools/x.py:\n  "Search: *": "Search: *"\n')
    assert "debt tools/x.py" in warning_of(root)


def test_ratchet_summary_counts_sets_not_lengths(tmp_path):
    """Twenty easy checks do not hide one lost check."""
    root = project(tmp_path)
    added = "\n".join(
        f"easy{i}:\n  description: Easy.\n  files: 'easy{i}/**'\n" for i in range(20))
    rewrite(root, "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n" + added)
    line = summary(root, "HEAD")
    assert "20 added" in line or "added" in line
    assert "new patterns:" in line and "easy0: 0 files, demands nothing" in line
    assert "Search: *" in warning_of(root)


def test_ratchet_deleted_file_and_rename(tmp_path):
    """A deleted file loses its checks; a rename with the same content loses nothing."""
    root = project(tmp_path)
    root.joinpath("tools/x.py").rename(root.joinpath("tools/y.py"))
    result = ratchet_result(root, "HEAD")
    assert result.losses == []
    root.joinpath("tools/y.py").unlink()
    result = ratchet_result(root, "HEAD")
    assert any("tools/y.py" in loss.detail or "tools/x.py" in loss.detail for loss in result.losses)
    assert any("is deleted" in loss.detail for loss in result.losses)


def test_ratchet_line_lost_from_pattern_with_no_files(tmp_path):
    """A line lost from a pattern that owns no files yet is still a loss."""
    patterns = "empty:\n  description: Empty.\n  files: 'none/{name}.py'\n  comment:\n    contain: 'Search: *'\n"
    root = project(tmp_path, patterns, {})
    rewrite(root, "empty:\n  description: Empty.\n  files: 'none/{name}.py'\n")
    result = ratchet_result(root, "HEAD")
    assert any("Search: *" in loss.detail for loss in result.losses)


def test_consent_code_is_stable_and_env_accepts_it(tmp_path, capsys, monkeypatch):
    """The code names the resolved base, losses and present demands, and env consent passes."""
    root = project(tmp_path)
    rewrite(root, "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n")
    first = ratchet_result(root, "HEAD")
    second = ratchet_result(root, "HEAD")
    assert first.code == second.code
    assert first.code != consent_code(first.resolved, [loss.detail for loss in first.losses])
    monkeypatch.setenv("LEKALO14_CONSENT", first.code)
    assert main(["check", "--base", "HEAD", str(root)]) == 0
    out = capsys.readouterr().out
    assert "with the permission code" in out and "permitted" in out and "Search: *" in out
    # A code for one loss does not consent to a different loss.
    root.joinpath(".lekalo14/patterns.yaml").write_text(
        "tool:\n  description: Tools.\n  files: 'tools/x.py'\n")
    other = ratchet_result(root, "HEAD")
    assert other.code != first.code
    monkeypatch.setenv("LEKALO14_CONSENT", first.code)
    assert main(["check", "--base", "HEAD", str(root)]) == 1
    out = capsys.readouterr().out
    assert other.code in out
    assert "STOPPED  the deploy will not pass:" in out


def test_consent_code_matches_manual_sha(tmp_path):
    """The code is the first 12 hex over the base, losses, demands and whole rules."""
    import hashlib
    from lekalo14.config import config_read
    from lekalo14.ratchet import _rules_detail
    root = project(tmp_path)
    rewrite(root, "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n")
    result = ratchet_result(root, "HEAD")
    config, errors = config_read(root)
    assert errors == []
    details = [loss.detail for loss in result.losses] + [
        "demands of tools/x.py: ", _rules_detail(config)]
    body = result.resolved + "\n" + "\n".join(sorted(details))
    assert result.code == hashlib.sha256(body.encode()).hexdigest()[:12]


def test_consent_with_no_loss_is_a_note(tmp_path, capsys, monkeypatch):
    """A permission code with nothing lost is a note, not an error."""
    root = project(tmp_path)
    monkeypatch.setenv("LEKALO14_CONSENT", "abc123abc123")
    assert main(["check", "--base", "HEAD", str(root)]) == 0
    assert "has no loss" in capsys.readouterr().out


def test_base_missing_is_an_error_never_a_silent_pass(tmp_path, capsys):
    """A base that does not exist is an error, and so is a shallow clone without it."""
    root = project(tmp_path)
    assert main(["check", "--base", "no-such-ref", str(root)]) == 1
    assert "no-such-ref" in capsys.readouterr().out
    old = subprocess.run(["git", "rev-list", "--max-parents=0", "HEAD"], cwd=root,
                         capture_output=True, text=True, check=True).stdout.strip()
    root.joinpath("second.txt").write_text("second\n")
    commit(root, "second")
    shallow = tmp_path / "shallow"
    subprocess.run(["git", "clone", "-q", "--depth", "1", f"file://{root}", str(shallow)],
                   check=True)
    assert main(["check", "--base", old, str(shallow)]) == 1
    assert old in capsys.readouterr().out


def test_first_run_without_earlier_description_passes_and_says_so(tmp_path, capsys):
    """A main branch with no .lekalo14 yet joins now: first run passes and says so."""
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
    assert main(["check", "--base", "master", str(root)]) == 0
    assert "no earlier rules" in capsys.readouterr().out


def test_profile_and_format_softening(tmp_path):
    """Changing the project profile from strict to soft is a loss."""
    root = project(tmp_path, patterns=BASE)
    root.joinpath(".lekalo14/project.yaml").write_text("format: 1\nprofile: strict\n")
    commit(root, "strict")
    root.joinpath(".lekalo14/project.yaml").write_text("format: 1\n")
    result = ratchet_result(root, "HEAD")
    assert any("profile strict -> soft" in loss.detail for loss in result.losses)


def test_new_pattern_with_files_is_no_loss_and_summary_names_it(tmp_path):
    """A new pattern, even a soft one, is no loss; summary names files and emptiness."""
    root = project(tmp_path)
    root.joinpath("new").mkdir()
    root.joinpath("new/a.py").write_text("x = 1\n")
    rewrite(root, BASE + "\nnew:\n  description: New.\n  files: 'new/{name}.py'\n"
                         "  text:\n    contain: 'x = *'\n")
    result = ratchet_result(root, "HEAD")
    assert result.losses == []
    assert any(name == "new" and count == 1 and not empty
               for name, count, empty in result.new_patterns)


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


def test_softening_on_new_branch_without_upstream(tmp_path):
    """A soften committed on a branch without upstream is compared with local master."""
    root = project(tmp_path)
    subprocess.run(["git", "checkout", "-q", "-b", "feature"], cwd=root, check=True)
    rewrite(root, "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n")
    commit(root, "soften")
    assert "Search: *" in warning_of(root)


def test_softening_on_pushed_branch_compares_with_master(tmp_path):
    """The upstream of a working branch is never the base; local master is."""
    root = project(tmp_path)
    subprocess.run(["git", "remote", "add", "origin", str(remote_of(tmp_path))],
                   cwd=root, check=True)
    subprocess.run(["git", "checkout", "-q", "-b", "feature"], cwd=root, check=True)
    rewrite(root, "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n")
    commit(root, "soften")
    subprocess.run(["git", "push", "-q", "-u", "origin", "feature"], cwd=root, check=True)
    assert "Search: *" in warning_of(root)


def test_softening_on_master_with_remote_compares_with_origin(tmp_path):
    """On master with a remote the remote default branch is the base, not HEAD."""
    root = project(tmp_path)
    subprocess.run(["git", "remote", "add", "origin", str(remote_of(tmp_path))],
                   cwd=root, check=True)
    subprocess.run(["git", "push", "-q", "origin", "master"], cwd=root, check=True)
    rewrite(root, "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n")
    commit(root, "soften")
    assert "Search: *" in warning_of(root)


def test_softening_without_any_remote_uses_previous_description(tmp_path):
    """Without remotes or another branch, the commit before the last description change is the base."""
    root = project(tmp_path)
    rewrite(root, "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n")
    commit(root, "soften")
    assert "Search: *" in warning_of(root)


def test_unreadable_description_with_base_is_an_error_with_reason(tmp_path, capsys):
    """A base description that cannot be read is an error with --base, with the reason."""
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
    assert main(["check", "--base", "master", str(root)]) == 1
    out = capsys.readouterr().out
    assert "valid YAML" in out
    assert "a git history" not in out
    assert main(["check", str(root)]) == 0
    warning = capsys.readouterr().out
    assert "the deploy will not pass" in warning
    assert "valid YAML" in warning


def test_consent_cuts_spaces_accepts_capitals_and_empty_is_no_consent(
        tmp_path, capsys, monkeypatch):
    """Consent ignores surrounding spaces and case; an empty value is no consent."""
    root = project(tmp_path)
    rewrite(root, "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n")
    result = ratchet_result(root, "HEAD")
    for value in (f"  {result.code.upper()}  ", result.code.lower()):
        monkeypatch.setenv("LEKALO14_CONSENT", value)
        assert main(["check", "--base", "HEAD", str(root)]) == 0
        assert "with the permission code" in capsys.readouterr().out
    for value in ("", "   "):
        monkeypatch.setenv("LEKALO14_CONSENT", value)
        assert main(["check", "--base", "HEAD", str(root)]) == 1
        out = capsys.readouterr().out
        assert "passed" not in out


def test_list_checks_new_fields(tmp_path):
    """The check list is file, pattern and requirement, without old kinds."""
    from lekalo14.config import config_read
    root = project(tmp_path)
    config, errors = config_read(root)
    assert errors == []
    checks = list_checks(config, ["tools/x.py"])
    assert ("tools/x.py", "tool", "owner") in checks
    assert ("tools/x.py", "tool", "contain comment:Search: *") in checks


def test_permission_code_covers_harmless_rule_changes(tmp_path):
    """The code follows the whole rule content, but not comments or YAML key order."""
    root = project(tmp_path)
    rewrite(root, "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n")
    first = ratchet_result(root, "HEAD")
    commented = ("# a new comment\n# and another one\ntool:\n"
                 "  files: 'tools/{name}.py'\n  description: Tools.\n")
    rewrite(root, commented)
    assert ratchet_result(root, "HEAD").code == first.code
    rewrite(root, "tool:\n  description: Tools changed.\n  files: 'tools/{name}.py'\n")
    assert ratchet_result(root, "HEAD").code != first.code
    rewrite(root, "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n")
    root.joinpath(".lekalo14/validators").mkdir()
    root.joinpath(".lekalo14/validators/unused.py").write_text(
        '"""Unused."""\n\nBAD = "bad"\n\n\ndef unused(file):\n'
        '    """Unused."""\n    return True\n')
    assert ratchet_result(root, "HEAD").code != first.code


def test_permission_code_covers_records_and_code_hashes(tmp_path):
    """Exception reasons, debt values and helper hashes all change the code."""
    root = project(tmp_path)
    rewrite(root, "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n")
    first = ratchet_result(root, "HEAD")
    root.joinpath(".lekalo14/exceptions.yaml").write_text(
        'tools/x.py:\n  "Search: *": because\n')
    second = ratchet_result(root, "HEAD")
    assert second.code != first.code
    root.joinpath(".lekalo14/exceptions.yaml").write_text(
        'tools/x.py:\n  "Search: *": another reason\n')
    assert ratchet_result(root, "HEAD").code != second.code
    root.joinpath(".lekalo14/exceptions.yaml").unlink()
    root.joinpath(".lekalo14/debt.yaml").write_text(
        'tools/x.py:\n  "Search: *": old\n')
    third = ratchet_result(root, "HEAD")
    root.joinpath(".lekalo14/debt.yaml").write_text(
        'tools/x.py:\n  "Search: *": other\n')
    assert ratchet_result(root, "HEAD").code != third.code
    root.joinpath(".lekalo14/debt.yaml").unlink()
    root.joinpath(".lekalo14/helpers").mkdir()
    root.joinpath(".lekalo14/helpers/one_two.py").write_text(
        '"""One."""\n\n\ndef one_two():\n    """One."""\n    return 1\n')
    assert ratchet_result(root, "HEAD").code != first.code
