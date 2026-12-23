"""docs/guide.md: the five steps run as written, in a real git project."""
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def test_guide_runs_as_written(tmp_path):
    """Each sh block of the guide works in order on an existing project."""
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    (root / "app.py").write_text('"""App.\n\nSearch: app\n"""\n')
    (root / "README.md").write_text("# app\n")
    guide = (REPO / "docs" / "guide.md").read_text(encoding="utf-8")
    blocks = re.findall(r"```sh\n(.*?)```", guide, re.S)
    assert len(blocks) == 5
    env = {"PATH": __import__("os").environ["PATH"],
           "PYTHONPATH": str(REPO), "HOME": str(tmp_path)}
    for block in blocks:
        script = block.replace("python ", f"{sys.executable} ", 1)
        run = subprocess.run(script, shell=True, cwd=root, env=env,
                             capture_output=True, text=True)
        assert run.returncode == 0, (script, run.stdout, run.stderr)
