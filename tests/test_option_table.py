"""Every option and environment variable with a lost rule: none may give exit 0."""
import argparse
import contextlib
import io
import itertools
import subprocess
import warnings

from lekalo14 import lekalo14_check, lekalo14_report
from lekalo14.cli import _parser, main

BASE_RULE = """app:
  description: App files.
  files: "app/{name}.py"
  comment:
    contain: "Search: *"
"""
LOST_RULE = """app:
  description: App files.
  files: "app/{name}.py"
"""


def lost_project(tmp_path):
    """A committed project whose working tree has a rule removed."""
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    (root / "app").mkdir()
    (root / "app/x.py").write_text("x = 1\n")
    folder = root / ".lekalo14"
    folder.mkdir()
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(BASE_RULE)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "base"], cwd=root, check=True)
    (folder / "patterns.yaml").write_text(LOST_RULE)
    return root


def check_parser():
    """The check subparser built by the command itself."""
    sub = next(action for action in _parser()._actions
               if isinstance(action, argparse._SubParsersAction))
    return sub.choices["check"]


def option_states():
    """Every state of every check option, derived from its argparse action."""
    rows = []
    for action in check_parser()._actions:
        if action.dest in ("help", "root", "base"):
            continue
        flag = action.option_strings[0]
        states = [([], None)]
        if isinstance(action, argparse._StoreTrueAction):
            states.append(([flag], True))
        else:
            states.extend(([flag, value], value) for value in action.choices or ["true"])
        rows.append((action.dest, states))
    return rows


def environment_states():
    """Every state of every LEKALO14_* variable the package reads."""
    from pathlib import Path
    import re
    source = "\n".join((Path(__file__).resolve().parents[1] / "lekalo14" / name)
                       .read_text(encoding="utf-8") for name in ("cli.py", "report.py"))
    names = sorted(set(re.findall(r"LEKALO14_[A-Z_]+", source)))
    states = [(name, None) for name in names]
    states += [(name, "not-the-code") for name in names]
    return states


def run_cli(root, monkeypatch, extra, consent):
    """Run one check in process with the given options and consent."""
    if consent is None:
        monkeypatch.delenv("LEKALO14_CONSENT", raising=False)
    else:
        monkeypatch.setenv("LEKALO14_CONSENT", consent)
    out = io.StringIO()
    err = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(["check", "--base", "HEAD", *extra, str(root)])
    return code, out.getvalue() + err.getvalue()


def test_every_option_combination_with_a_lost_rule_fails(tmp_path, monkeypatch):
    """Generated from the parser, no option combination with a lost rule exits 0."""
    root = lost_project(tmp_path)
    rows = option_states()
    names = [name for name, _states in rows]
    assert "only" in names and "pay" in names
    states = [options for _name, options in rows]
    for combo in itertools.product(*states):
        extra = [word for words, _value in combo for word in words]
        only = any(name == "only" and value for (name, _options), (_words, value)
                   in zip(rows, combo))
        for env_name, consent in environment_states():
            code, output = run_cli(root, monkeypatch, extra, consent)
            where = f"{extra} {env_name}={consent!r}"
            if only:
                assert code == 2, where
                assert "--only" in output and "--base" in output, where
            else:
                assert code != 0, where


def test_every_public_check_parameter_with_a_lost_rule_is_not_silent(tmp_path):
    """Every profile and only of lekalo14_check either warns or names the loss."""
    root = lost_project(tmp_path)
    for profile in (None, "soft", "strict"):
        for only in (None, "files", "structure", "patterns"):
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                errors = lekalo14_check(root, profile=profile, only=only)
            message = "\n".join(str(item.message) for item in caught) + "\n".join(errors)
            assert "softer" in message or "LOST" in message, (profile, only)


def test_every_public_report_parameter_with_a_lost_rule_is_not_silent(tmp_path):
    """Every profile and only of lekalo14_report, with a base, names or refuses the loss."""
    root = lost_project(tmp_path)
    for profile in (None, "soft", "strict"):
        for only in (None, "files", "structure", "patterns"):
            for base in (None, "HEAD"):
                if only and base:
                    try:
                        faults = lekalo14_report(root, profile=profile, only=only, base=base)
                    except ValueError as exc:
                        assert "--only" in str(exc) and "--base" in str(exc)
                    else:
                        raise AssertionError(f"no refusal for {profile} {only} {base}: {faults}")
                elif base:
                    faults = [str(fault) for fault in
                              lekalo14_report(root, profile=profile, only=only, base=base)]
                    assert any("LOST" in one or "softer" in one or "permission" in one
                               for one in faults), (profile, only, base, faults)
