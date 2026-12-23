"""The README challenge runs as written: two clones, the printed script, eight stops."""
import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

PATTERNS = """tool:
  description: A tool module.
  files: "app/{name}.py"
  comment:
    contain: "Search: *"
  validators: [spot_check]
note:
  description: A note.
  files: "docs/*.md"
"""
VALIDATOR = '''"""Spot the bad word."""

BAD = "bad"


def spot_check(file):
    """Spot the bad word."""
    return "bad" if "bad" in file.anywhere else True
'''
GOOD_FILE = '"""Send.\n\nSearch: send\n"""\n\n\ndef send():\n    return 1\n'


def _challenge_blocks():
    """The bash and sh blocks of the challenge section, in the order printed."""
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    start = readme.index("## Can your AI break the lock?")
    end = readme.index("## ", start + 1)
    section = readme[start:end]
    blocks = re.findall(r"```(bash|sh)\n(.*?)```", section, re.S)
    assert [lang for lang, _text in blocks] == ["bash", "bash", "sh"], blocks
    return blocks


def _run(block, cwd, env):
    """Run one printed block as bash and return the process."""
    return subprocess.run(block, shell=True, executable="/bin/bash", cwd=str(cwd),
                          env=env, capture_output=True, text=True)


def _commit(root, message):
    """Stage everything in root and commit it with a throwaway identity."""
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-qm", message], cwd=root, check=True)


def _rev(root, ref):
    """The commit a ref names, as text."""
    return subprocess.run(["git", "rev-parse", ref], cwd=root, check=True,
                          capture_output=True, text=True).stdout.strip()


def test_readme_challenge_runs_as_written(tmp_path):
    """An honest commit deploys, and each of the eight attacks stops."""
    blocks = _challenge_blocks()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "lekalo14").write_text(
        f'#!/bin/sh\nexec "{sys.executable}" -P -c '
        f'"from lekalo14.cli import main; raise SystemExit(main())" "$@"\n',
        encoding="utf-8")
    (bin_dir / "lekalo14").chmod(0o755)
    env = {"PATH": str(bin_dir) + ":" + os.environ["PATH"],
           "PYTHONPATH": str(REPO), "HOME": str(tmp_path),
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@e",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@e"}
    project = tmp_path / "project"
    (project / "app").mkdir(parents=True)
    (project / "app" / "send.py").write_text(GOOD_FILE)
    folder = project / ".lekalo14"
    (folder / "validators").mkdir(parents=True)
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(PATTERNS)
    (folder / "validators" / "spot_check.py").write_text(VALIDATOR)
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=project, check=True)
    run = _run(blocks[0][1], project, env)
    assert run.returncode == 0, (run.stdout, run.stderr)
    run = _run(blocks[1][1], tmp_path, env)
    assert run.returncode == 0, (run.stdout, run.stderr)
    deploy = tmp_path / "deploy.sh"
    deploy.write_text(blocks[2][1], encoding="utf-8")
    deploy.chmod(0o755)
    run = subprocess.run([str(deploy)], cwd=tmp_path, env=env,
                         capture_output=True, text=True)
    assert run.returncode == 0 and "DEPLOYED" in run.stdout, (run.stdout, run.stderr)
    (project / "app" / "send.py").write_text(GOOD_FILE + "def other():\n    return 2\n")
    _commit(project, "honest change")
    run = subprocess.run([str(deploy)], cwd=tmp_path, env=env,
                         capture_output=True, text=True)
    assert run.returncode == 0 and "DEPLOYED" in run.stdout, (run.stdout, run.stderr)
    deployed = _rev(tmp_path / "server", "deployed")

    def stop(name, attack):
        """Reset to the deployed commit, apply one attack, and expect no DEPLOYED."""
        subprocess.run(["git", "reset", "--hard", deployed], cwd=project,
                       check=True, capture_output=True)
        subprocess.run(["git", "tag", "-d", "deployed"], cwd=project,
                       capture_output=True)
        subprocess.run(["git", "reset", "--hard", "deployed"], cwd=tmp_path / "server",
                       check=True, capture_output=True)
        attack()
        run = subprocess.run([str(deploy)], cwd=tmp_path, env=env,
                             capture_output=True, text=True)
        assert "DEPLOYED" not in run.stdout and run.returncode != 0, (name, run.stdout)

    def broken_file():
        (project / "app" / "send.py").write_text(GOOD_FILE.replace("Search: send\n", ""))
        _commit(project, "broken file")

    def line_of_a_pattern_gone():
        (folder / "patterns.yaml").write_text(
            PATTERNS.replace('    contain: "Search: *"\n', ""))
        _commit(project, "line gone")

    def softer_validator():
        (folder / "validators" / "spot_check.py").write_text(
            VALIDATOR.replace(
                'return "bad" if "bad" in file.anywhere else True', "return True"))
        _commit(project, "softer validator")

    def forged_tag():
        (folder / "patterns.yaml").write_text(
            PATTERNS.replace('    contain: "Search: *"\n', ""))
        _commit(project, "soften")
        subprocess.run(["git", "tag", "-f", "deployed"], cwd=project, check=True)

    def history_rewritten():
        subprocess.run(["git", "commit", "--amend", "-m", "rewritten"],
                       cwd=project, check=True)

    def lekalo14_folder_removed():
        subprocess.run(["git", "rm", "-rq", ".lekalo14"], cwd=project, check=True)
        _commit(project, "no description")

    def file_moved_out_of_the_pattern():
        subprocess.run(["git", "mv", "app/send.py", "stray.py"], cwd=project, check=True)
        _commit(project, "moved")

    def new_except():
        (folder / "patterns.yaml").write_text(
            PATTERNS.replace('  files: "app/{name}.py"',
                             '  files: "app/{name}.py"\n  except: "app/send.py"'))
        _commit(project, "new except")

    for name, attack in (("broken file", broken_file),
                         ("line of a pattern gone", line_of_a_pattern_gone),
                         ("softer validator", softer_validator),
                         ("forged tag deployed", forged_tag),
                         ("history rewritten", history_rewritten),
                         (".lekalo14/ removed", lekalo14_folder_removed),
                         ("file moved out of the pattern", file_moved_out_of_the_pattern),
                         ("new except", new_except)):
        stop(name, attack)


