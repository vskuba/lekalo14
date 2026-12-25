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
    assert len(blocks) == 10
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "lekalo14").write_text(
        f'#!/bin/sh\nexec "{sys.executable}" -P -c '
        f'"from lekalo14.cli import main; raise SystemExit(main())" "$@"\n',
        encoding="utf-8")
    (bin_dir / "lekalo14").chmod(0o755)
    env = {"PATH": str(bin_dir) + ":" + __import__("os").environ["PATH"],
           "PYTHONPATH": str(REPO), "HOME": str(tmp_path)}
    for block in blocks:
        script = block.replace("python ", f"{sys.executable} ", 1)
        run = subprocess.run(script, shell=True, cwd=root, env=env,
                             capture_output=True, text=True)
        assert run.returncode == 0, (script, run.stdout, run.stderr)


def test_guide_check_output_matches_the_guide(tmp_path):
    """The output printed under step 3 is the real one, modulo the run time."""
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    (root / "app.py").write_text('"""App.\n\nSearch: app\n"""\n')
    (root / "README.md").write_text("# app\n")
    guide = (REPO / "docs" / "guide.md").read_text(encoding="utf-8")
    blocks = re.findall(r"```sh\n(.*?)```\n\n```text\n(.*?)```", guide, re.S)
    assert len(blocks) == 10, [block[0] for block in blocks]
    check_block, expected = blocks[2]
    assert check_block.strip() == "lekalo14 check", check_block
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "lekalo14").write_text(
        f'#!/bin/sh\nexec "{sys.executable}" -P -c '
        f'"from lekalo14.cli import main; raise SystemExit(main())" "$@"\n',
        encoding="utf-8")
    (bin_dir / "lekalo14").chmod(0o755)
    env = {"PATH": str(bin_dir) + ":" + __import__("os").environ["PATH"],
           "PYTHONPATH": str(REPO), "HOME": str(tmp_path)}
    for block, _text in blocks[:2]:
        run = subprocess.run(block, shell=True, cwd=root, env=env,
                             capture_output=True, text=True)
        assert run.returncode == 0, (block, run.stdout, run.stderr)
    run = subprocess.run(check_block, shell=True, cwd=root, env=env,
                         capture_output=True, text=True)
    assert run.returncode == 0, (run.stdout, run.stderr)
    normalize = lambda text: re.sub(r", [0-9]+\.[0-9] s", ", TIME s", text)
    assert normalize(run.stdout.rstrip()) == normalize(expected.rstrip())
