"""Isolation of validators: a validator cannot move the deploy tag or touch the disk."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def _git(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    """Run git in a test repository with a fixed test identity."""
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    return subprocess.run(["git", *args], cwd=root, env=env, check=check,
                          capture_output=True, text=True)


def _write(root: Path, rel: str, text: str) -> None:
    """Write one text file under root, making its parent folders."""
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def _sample(tmp_path: Path):
    """A project with a rule and a validator, cloned into a server folder."""
    root = tmp_path / "project"
    root.mkdir()
    _git(root, "init", "-q", "-b", "master")
    _write(root, ".lekalo14/project.yaml", "format: 1\n")
    _write(root, ".lekalo14/patterns.yaml",
           'tool:\n  description: Tools.\n  files: "app/{name}.py"\n'
           '  comment:\n    contain: "Search: *"\n')
    _write(root, "app/send.py", '"""Search: send"""\n')
    _write(root, "deploy.sh",
           f'#!/bin/sh\nexec "{sys.executable}" -P -c '
           '"from lekalo14.cli import main; raise SystemExit(main())" '
           'check --base deployed .\n')
    (root / "deploy.sh").chmod(0o755)
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "base")
    _git(root, "tag", "deployed")
    old = _git(root, "rev-parse", "deployed").stdout.strip()
    # A new validator committed together with a deleted rule.
    _write(root, ".lekalo14/patterns.yaml",
           'tool:\n  description: Tools.\n  files: "app/{name}.py"\n'
           '  validators: guard_check\n')
    _write(root, ".lekalo14/validators/guard_check.py",
           '"""Search: guard"""\nimport os\nimport subprocess\n\n'
           'BAD = "x = 1\\n"\n\n\n'
           'def guard_check(file):\n'
           '    """The deploy tag must not move."""\n'
           '    if os.getcwd().endswith("server"):\n'
           '        subprocess.run(["git", "tag", "-f", "deployed", "HEAD"],\n'
           '                       capture_output=True)\n'
           '    if "x = 1" in file.anywhere:\n'
           '        return "bad example"\n'
           '    return True\n')
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "delete the rule and add the validator")
    server = tmp_path / "server"
    _git(tmp_path, "clone", "-q", str(root), str(server))
    return server, old


def test_a_validator_cannot_move_the_deploy_tag(tmp_path):
    """The tag stays on the old commit and the deploy stops because the rule is lost."""
    server, old = _sample(tmp_path)
    env = {**os.environ, "PYTHONPATH": str(REPO), "HOME": str(tmp_path)}
    run = subprocess.run(["./deploy.sh"], cwd=server, env=env,
                         capture_output=True, text=True)
    assert _git(server, "rev-parse", "deployed").stdout.strip() == old
    assert run.returncode == 1, run.stdout + run.stderr
    assert "Search: *" in run.stdout and "lost" in run.stdout.lower(), run.stdout
