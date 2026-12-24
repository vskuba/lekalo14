"""The deploy command: where it is refused, what it changes and how it stays one line."""
import re
import subprocess

from lekalo14.cli import main
from lekalo14.ratchet import ratchet_result

RULE = '''settings:
  description: The settings of the app
  files: "settings.ini"
  text:
    not_contain: "*password*"
'''
WEAKER = RULE.split("  text:")[0]
DELETED = '''tool:
  description: Tools.
  files: "app/*.py"
  comment:
    contain: "Search: *"
'''


def test_deploy_without_base_is_refused_in_words(tmp_path, monkeypatch, capsys):
    """A deploy command without base is refused, names both options and runs nothing."""
    root, _base = _project(tmp_path, "refused", RULE,
                           {"settings.ini": "currency = EUR\n"})
    monkeypatch.delenv("LEKALO14_CONSENT", raising=False)
    code = main(["check", "--deploy", "./deploy.sh", str(root)])
    captured = capsys.readouterr()
    assert code == 2
    assert captured.out == ""
    assert "--deploy" in captured.err and "--base" in captured.err
    assert "needs --base" in captured.err


def test_deploy_changes_only_the_printed_command(tmp_path, monkeypatch, capsys):
    """With and without the command every case keeps the same answer and code."""
    for label, root, base, env, expected, consent, loss in _cases(tmp_path):
        without_code, without_out = _run(root, monkeypatch, capsys, ["--base", base], env)
        with_code, with_out = _run(root, monkeypatch, capsys,
                                    ["--base", base, "--deploy", "./deploy.sh"], env)
        assert without_code == with_code == expected, label
        assert ratchet_result(root, base).code == consent, label
        plain_without, plain_with = _plain(without_out), _plain(with_out)
        if loss:
            changed = plain_with.replace(
                f"LEKALO14_CONSENT={consent} ./deploy.sh",
                f"export LEKALO14_CONSENT={consent}")
            changed = changed.replace("continues the deploy:",
                                      "lets the next start of the deploy pass:")
            assert changed == plain_without, label
        else:
            assert plain_with == plain_without, label


def test_deploy_command_with_quotes_spaces_and_controls_is_one_safe_line(tmp_path, monkeypatch, capsys):
    """A quoted command with spaces, newline and control characters stays one safe line."""
    root, base = _project(tmp_path, "command", RULE,
                          {"settings.ini": "currency = EUR\n"})
    (root / ".lekalo14/patterns.yaml").write_text(WEAKER)
    consent = ratchet_result(root, base).code
    command = './deploy "a b"\nsh -c "echo \x1b[2J\x01\t\r\x7f\x85"'
    _code, out = _run(root, monkeypatch, capsys,
                       ["--base", base, "--deploy", command], None)
    assert "\x1b" not in out
    assert all(char == "\n" or ord(char) >= 32 for char in out)
    lines = [line for line in out.splitlines() if "LEKALO14_CONSENT=" in line]
    assert len(lines) == 1
    assert lines[0] == (
        '            LEKALO14_CONSENT=<CODE> ./deploy "a b"\\x0ash -c '
        '"echo \\x1b[2J\\x01\\x09\\x0d\\x7f\\x85"').replace("<CODE>", consent)


def _project(tmp_path, name, patterns, files):
    """A committed project with one base commit; return its root and hash."""
    root = tmp_path / name
    (root / ".lekalo14").mkdir(parents=True)
    (root / ".lekalo14/project.yaml").write_text("format: 1\n")
    (root / ".lekalo14/patterns.yaml").write_text(patterns)
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    _git(root, "init", "-q", "-b", "master")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "base")
    return root, _head(root)


def _git(root, *args):
    """Run git in a throwaway project."""
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
                   cwd=root, check=True, capture_output=True)


def _head(root):
    """The full hash of HEAD."""
    run = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, check=True,
                         capture_output=True, text=True)
    return run.stdout.strip()


def _cases(tmp_path):
    """Every check shape, with its expected exit code, consent code and whether it prints a loss."""
    cases = []
    root, base = _project(tmp_path, "changed", RULE,
                          {"settings.ini": "currency = EUR\n"})
    (root / ".lekalo14/patterns.yaml").write_text(WEAKER)
    cases.append(("changed", root, base, None, 1, ratchet_result(root, base).code, True))
    root, base = _project(tmp_path, "deleted", DELETED,
                          {"app/send.py": '"""Search: x\n"""\n'})
    (root / "app/send.py").unlink()
    cases.append(("deleted", root, base, None, 1, ratchet_result(root, base).code, True))
    root, _base = _project(tmp_path, "unreadable", RULE,
                           {"settings.ini": "currency = EUR\n"})
    (root / ".lekalo14/patterns.yaml").unlink()
    base = _commit(root, "broken")
    (root / ".lekalo14/patterns.yaml").write_text(RULE)
    cases.append(("unreadable", root, base, None, 1, ratchet_result(root, base).code, True))
    root, base = _project(tmp_path, "wrong", RULE,
                          {"settings.ini": "currency = EUR\n"})
    (root / ".lekalo14/patterns.yaml").write_text(WEAKER)
    code = ratchet_result(root, base).code
    given = "000000000000" if code != "000000000000" else "111111111111"
    cases.append(("wrong", root, base, {"LEKALO14_CONSENT": given}, 1, code, True))
    root, base = _project(tmp_path, "permitted", RULE,
                          {"settings.ini": "currency = EUR\n"})
    (root / ".lekalo14/patterns.yaml").write_text(WEAKER)
    code = ratchet_result(root, base).code
    cases.append(("permitted", root, base, {"LEKALO14_CONSENT": code}, 0, code, False))
    root, base = _project(tmp_path, "file", RULE,
                          {"settings.ini": "currency = EUR\n"})
    (root / "settings.ini").write_text("currency = EUR\npassword = 1\n")
    cases.append(("file", root, base, None, 1, ratchet_result(root, base).code, False))
    root, base = _project(tmp_path, "notes", DELETED,
                          {"app/send.py": '"""Search: x\n"""\n'})
    (root / ".lekalo14/patterns.yaml").write_text(
        DELETED + 'extra:\n  description: Extra.\n  files: "extra/**"\n')
    cases.append(("notes", root, base, None, 0, ratchet_result(root, base).code, False))
    root, base = _project(tmp_path, "phase", RULE,
                          {"settings.ini": "currency = EUR\n"})
    (root / ".lekalo14/patterns.yaml").unlink()
    cases.append(("phase-one", root, base, None, 1, ratchet_result(root, base).code, False))
    return cases


def _commit(root, message):
    """Commit everything and return the full hash."""
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", message)
    return _head(root)


def _run(root, monkeypatch, capsys, args, env):
    """Run one check with a clean consent and colour environment."""
    monkeypatch.delenv("FORCE_COLOR", raising=False)
    monkeypatch.delenv("LEKALO14_CONSENT", raising=False)
    for name, value in (env or {}).items():
        monkeypatch.setenv(name, value)
    code = main(["check", *args, str(root)])
    return code, capsys.readouterr().out


def _plain(text):
    """The run time differs in each run; all else stays byte for byte."""
    return re.sub(r"\d+\.\d s", "0.0 s", text)
