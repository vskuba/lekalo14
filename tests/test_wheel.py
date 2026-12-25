"""The wheel carries the package and its .lekalo14 folder, from tracked files only."""
import os
import subprocess
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def _repo_files():
    """Every file git knows in the worktree: tracked, plus not-yet-tracked ones."""
    run = subprocess.run(["git", "-C", str(REPO), "ls-files", "-z", "--cached",
                          "--others", "--exclude-standard"],
                         check=True, capture_output=True)
    return [os.fsdecode(part) for part in run.stdout.split(b"\0") if part]


def test_wheel_contains_the_builtin_patterns(tmp_path):
    """A wheel built from a clean copy of the repo files holds the .lekalo14 folder only."""
    files = _repo_files()
    clean = tmp_path / "clean"
    clean.mkdir()
    for rel in files:
        target = clean / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((REPO / rel).read_bytes())
    out = tmp_path / "wheel"
    out.mkdir()
    subprocess.run(
        ["python3", "-m", "pip", "wheel", "--no-build-isolation", "-w", str(out),
         str(clean)], check=True, capture_output=True, text=True)
    wheels = list(out.glob("lekalo14-*.whl"))
    assert len(wheels) == 1
    names = zipfile.ZipFile(wheels[0]).namelist()
    for name in ("lekalo14/__init__.py", "lekalo14/cli.py", "lekalo14/page.html",
                 "lekalo14/.lekalo14/patterns.yaml",
                 "lekalo14/.lekalo14/project.yaml"):
        assert name in names, name
    package_data = {rel for rel in files
                    if rel.startswith("lekalo14/.lekalo14/")
                    and rel.endswith((".yaml", ".py"))}
    for rel in sorted(package_data):
        assert rel in names, rel
    for name in names:
        if name.startswith("lekalo14/.lekalo14/") and not name.endswith("/"):
            assert name in package_data, name
    assert not any(name.startswith("lekalo14/builtin/") for name in names)
