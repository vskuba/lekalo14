"""The words of a loss, the warning before a deploy and the deploy's own stop."""
import os
import subprocess
import sys
import warnings
from pathlib import Path

from lekalo14 import lekalo14_check
from lekalo14.cli import main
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
    folder.mkdir()
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(patterns)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "base"], cwd=root, check=True)
    return root


def warning_of(root):
    """Return the warning text emitted by the check API."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        errors = lekalo14_check(root)
    assert errors == []
    return "\n".join(str(item.message) for item in caught)


BASE = """tool:
  description: Tools.
  files: "app/*.py"
  comment:
    contain: "Search: *"
"""


def test_loss_line_is_junior_readable(tmp_path):
    """A lost rule names the file, the quoted line, its place and the pattern."""
    root = project(tmp_path, BASE, {"app/pay.py": '"""Search: x\n"""\n'})
    (root / ".lekalo14/patterns.yaml").write_text(
        'tool:\n  description: Tools.\n  files: "app/*.py"\n')
    result = ratchet_result(root, "HEAD")
    assert [loss.detail for loss in result.losses] == [
        'app/pay.py: "Search: *" is no longer checked in its comments (pattern tool)']


def test_one_requirement_on_many_files_is_one_line_with_first_three(tmp_path):
    """The same requirement lost on many files is one line with the count and first three."""
    files = {f"app/{name}.py": '"""Search: x\n"""\n' for name in ("a", "b", "c", "d")}
    root = project(tmp_path, BASE, files)
    (root / ".lekalo14/patterns.yaml").write_text(
        'tool:\n  description: Tools.\n  files: "app/*.py"\n')
    result = ratchet_result(root, "HEAD")
    assert [loss.detail for loss in result.losses] == [
        '4 files (app/a.py, app/b.py, app/c.py): "Search: *" is no longer checked '
        "in its comments (pattern tool)"]


def test_deleted_file_line_and_warning_template(tmp_path, capsys):
    """A deleted file has its own line, and the warning ends the command's output."""
    root = project(tmp_path, BASE, {"app/send.py": '"""Search: x\n"""\n'})
    (root / "app/send.py").unlink()
    result = ratchet_result(root)
    assert [loss.detail for loss in result.losses] == [
        'app/send.py is deleted: "Search: *" is no longer checked']
    assert main(["check", str(root)]) == 0
    out = capsys.readouterr().out
    expected = "\n".join([
        'LOST     app/send.py is deleted: "Search: *" is no longer checked',
        "",
        "         ATTENTION! This deploy loses a check for good. There are two ways:",
        "",
        "         1. Keep the check: put back the file that was deleted or moved.",
        "         2. Agree to lose it: a person runs this command on the server.",
        "            It accepts the loss and lets the next start of the deploy pass:",
        "",
        f"            export LEKALO14_CONSENT={result.code}",
        "",
        "            From then on nobody will be asked about it again.",
        "            The code fits only this change; any later change of .lekalo14/ needs a new one.",
        "",
        f"         This check compared with {result.ref[:12]}; the deploy decides by its own base.",
    ])
    assert out.rstrip().endswith(expected)
    message = warning_of(root)
    assert result.code in message
    assert "a person runs" in message
    assert 'app/send.py is deleted: "Search: *" is no longer checked' in message


def test_deploy_stops_until_consent_and_warning_is_not_a_pass(tmp_path, capsys, monkeypatch):
    """Without --base it warns and passes; the deploy stops with the same text."""
    root = project(tmp_path, BASE, {"app/send.py": '"""Search: x\n"""\n'})
    (root / "app/send.py").unlink()
    result = ratchet_result(root, "HEAD")
    assert main(["check", str(root)]) == 0
    local = capsys.readouterr().out
    assert "the deploy will not pass" in local
    assert "the deploy is stopped" not in local
    assert main(["check", "--base", "HEAD", str(root)]) == 1
    deploy = capsys.readouterr().out
    assert deploy.splitlines()[0] == "STOPPED  the deploy will not pass: 1 rule is lost"
    assert "STOPPED  the deploy will not pass: 1 rule is lost" in deploy
    stopped = "\n".join([
        'LOST     app/send.py is deleted: "Search: *" is no longer checked',
        "",
        "         ATTENTION! This deploy loses a check for good. There are two ways:",
        "",
        "         1. Keep the check: put back the file that was deleted or moved.",
        "         2. Agree to lose it: a person runs this command on the server.",
        "            It accepts the loss and lets the next start of the deploy pass:",
        "",
        f"            export LEKALO14_CONSENT={result.code}",
        "",
        "            From then on nobody will be asked about it again.",
        "            The code fits only this change; any later change of .lekalo14/ needs a new one.",
    ])
    assert stopped in deploy
    monkeypatch.setenv("LEKALO14_CONSENT", result.code)
    assert main(["check", "--base", "HEAD", str(root)]) == 0
    accepted = capsys.readouterr().out
    assert "the deploy is stopped" not in accepted
    assert "permitted" in accepted
    assert "with the permission code" in accepted


def test_pytest_green_output_shows_the_warning(tmp_path):
    """A green pytest -q run still shows the warning text, not just a count."""
    root = project(tmp_path, BASE, {"app/send.py": '"""Search: x\n"""\n'})
    (root / "app/send.py").unlink()
    runner = tmp_path / "runner"
    runner.mkdir()
    (runner / "test_own.py").write_text(
        "from pathlib import Path\n"
        "from lekalo14 import lekalo14_check\n\n"
        "def test_own():\n"
        '    """Own check."""\n'
        f"    assert lekalo14_check(Path({str(root)!r})) == []\n")
    env = dict(os.environ)
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
    run = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=runner,
                         env=env, capture_output=True, text=True)
    output = run.stdout + run.stderr
    assert run.returncode == 0, output
    assert "the deploy will not pass" in output
    assert 'app/send.py is deleted: "Search: *" is no longer checked' in output
    assert "1 passed" in output


def test_unreadable_base_warns_without_base_and_errors_with_base(tmp_path, capsys):
    """An unreadable earlier description is a warning without --base and an error with it."""
    root = project(tmp_path, BASE, {"app/pay.py": '"""Search: x\n"""\n'})
    (root / ".lekalo14/patterns.yaml").write_text("tool: [unclosed\n")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "broken"], cwd=root, check=True)
    subprocess.run(["git", "checkout", "-q", "-b", "feature"], cwd=root, check=True)
    (root / ".lekalo14/patterns.yaml").write_text(BASE)
    assert main(["check", "--base", "master", str(root)]) == 1
    assert "valid YAML" in capsys.readouterr().out
    assert main(["check", str(root)]) == 0
    out = capsys.readouterr().out
    assert "the deploy will not pass" in out
    assert "cannot be read" in out
    assert "valid YAML" in out
