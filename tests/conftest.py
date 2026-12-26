"""Run the tests with bytecode writing on, so a write into a project is visible."""
import os

# A clean machine has no name for git, and the settings of a person must not change a test.
os.environ.update(
    GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
    GIT_AUTHOR_NAME="test", GIT_AUTHOR_EMAIL="test@example.com",
    GIT_COMMITTER_NAME="test", GIT_COMMITTER_EMAIL="test@example.com")


import subprocess
import sys

import pytest

os.environ.pop("PYTHONDONTWRITEBYTECODE", None)
sys.dont_write_bytecode = False


TOOL = 'tool:\n  description: Tools.\n  files: "app/*.py"\n'


@pytest.fixture
def softer(tmp_path):
    """Commit a project, change its files, and answer with the losses the lock finds."""
    from lekalo14.ratchet import ratchet_result

    def write(files):
        for name, text in files.items():
            path = tmp_path / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if text is None:
                path.unlink()
            else:
                path.write_text(text)

    def losses(before, after):
        write({".lekalo14/project.yaml": "format: 1\n", ".lekalo14/patterns.yaml": TOOL} | before)
        for command in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "base"]):
            subprocess.run(["git", *command], cwd=tmp_path, check=True)
        same = ratchet_result(tmp_path, "HEAD")
        assert not same.losses and not same.errors, same
        write(after)
        return [loss.detail for loss in ratchet_result(tmp_path, "HEAD").losses]

    return losses
