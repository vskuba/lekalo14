"""Performance: a thousand files check in under two seconds."""
import subprocess
import time

from lekalo14 import lekalo14_check


def test_thousand_files_under_two_seconds(tmp_path):
    """1000 files, one free pattern: the whole check stays under 2 seconds."""
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    for index in range(1000):
        folder = root / f"src/pkg{index % 50}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"mod{index}.py").write_text("x = 1\n")
    folder = root / ".lekalo14"
    folder.mkdir()
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(
        "source:\n  why: Source files.\n  files: 'src/**/*.py'\n  type: free\n")
    started = time.perf_counter()
    assert lekalo14_check(root) == []
    assert time.perf_counter() - started < 2.0
