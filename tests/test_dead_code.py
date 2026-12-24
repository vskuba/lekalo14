"""Dead helpers are gone and a broken proposal is not mistaken for an old package."""
import subprocess

import pytest

import lekalo14
from lekalo14 import cli, files, judge, runner


def test_dead_helpers_are_gone():
    """The unreferenced helpers of the old check paths no longer exist."""
    gone = {
        cli: ("_load_phase", "_phase_faults"),
        files: ("_walk_names",),
        judge: ("_workers", "_validator_names", "_probe_run", "_ask_share"),
        runner: ("judge_validator",),
    }
    for module, names in gone.items():
        for name in names:
            assert not hasattr(module, name), f"{module.__name__}.{name}"


def test_a_broken_proposal_is_not_mistaken_for_an_old_package(tmp_path, monkeypatch):
    """An ImportError inside propose_files is raised, not turned into a starter folder."""
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    (root / "app.py").write_text('"""App."""\n')
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "base"], cwd=root, check=True)
    import lekalo14.propose as propose

    def broken(project):
        raise ImportError("inside the proposal")

    monkeypatch.setattr(propose, "propose_files", broken)
    with pytest.raises(ImportError, match="inside the proposal"):
        cli.main(["init", str(root)])
    assert not (root / ".lekalo14").exists()
