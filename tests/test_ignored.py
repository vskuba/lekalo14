"""project_local.yaml: the settings of one machine over project.yaml, out of git; the map changes its `ignore`."""
import subprocess

import pytest

from lekalo14.cli import main
from lekalo14.config import config_read
from lekalo14.ignored import ignored_config, ignored_rows, ignored_write
from lekalo14.report import check_outcome

PATTERNS = """code:
  description: All code
  files: "src/**"
  anywhere:
    not_contain: "*forbidden*"
"""
IGNORE = 'format: 1\nignore:\n  - files: "src/old/**"\n    description: nobody runs it\n'
LOCAL = ".lekalo14/project_local.yaml"
LOCAL_IGNORE = IGNORE.replace("format: 1", "import: project.yaml")


def git(root, *words):
    """Run git in the project."""
    subprocess.run(["git", *words], cwd=root, check=True)


@pytest.fixture()
def project(tmp_path):
    """A committed project with its project.yaml."""
    root = tmp_path / "shop"
    for name, text in {".lekalo14/project.yaml": "format: 1\n", ".lekalo14/patterns.yaml": PATTERNS,
                       "src/new/a.py": "x = 1\n", "src/old/b.py": "x = 1\n"}.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    git(root, "init", "-q", "-b", "master")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "base")
    return root


def lost(root):
    """The lost rules against the last commit."""
    return [one.detail for one in check_outcome(root, base="HEAD").lock.result.losses]


def ignored(root):
    """The rules the map follows."""
    config, errors = ignored_config(root)
    assert errors == []
    return [entry["files"][0].raw for entry in config.ignore]


def test_the_local_file_goes_first_and_project_yaml_stands_in_for_it(project):
    """Without it, or without `ignore` in it, the list of project.yaml works; with it that list is replaced."""
    (project / ".lekalo14/project.yaml").write_text(IGNORE + "timeout: 90\n")
    local = project / LOCAL
    assert ignored(project) == ["src/old/**"]
    local.write_text("import: project.yaml\n")
    assert ignored(project) == ["src/old/**"]
    local.write_text(LOCAL_IGNORE.replace("src/old", "docs"))
    assert ignored(project) == ["docs/**"] and ignored_config(project)[0].timeout == 90
    local.write_text("import: project.yaml\nignore: []\ntimeout: 5\n")
    assert ignored(project) == [] and ignored_config(project)[0].timeout == 5


@pytest.mark.parametrize("text, name", [("ignore: []\n", "import"), ("import: other.yaml\n", "import"),
                                        ("import: project.yaml\nprofile: soft\n", "profile"), ("- a\n", "project_local")])
def test_a_wrong_local_file_is_named(project, text, name):
    """It must import project.yaml, and it cannot make the check softer."""
    (project / LOCAL).write_text(text)
    errors = config_read(project)[1]
    assert [one.file for one in errors] == [LOCAL] and name in str(errors[0])


def test_a_local_ignore_leaves_the_check_and_the_lock_whole(project):
    """What only this machine ignores is still checked and asks nobody for consent, unlike a rule of project.yaml."""
    (project / "src/old/b.py").write_text("forbidden\n")
    main(["init", str(project)])
    (project / LOCAL).write_text(LOCAL_IGNORE)
    assert [one.file for one in check_outcome(project).errors] == ["src/old/b.py"]
    assert lost(project) == []
    (project / ".lekalo14/project.yaml").write_text(IGNORE)
    assert check_outcome(project).errors == [] and lost(project) == ["ignore src/old/** is new"]


def test_init_writes_the_local_file_and_hides_it(project, capsys):
    """In a new project, and in a clone that has the rules and lacks only this file."""
    assert main(["init", str(project)]) == 0
    assert f"wrote: {LOCAL}" in capsys.readouterr().out
    fresh = project.parent / "fresh"
    (fresh / "src").mkdir(parents=True)
    (fresh / "src/a.py").write_text("x = 1\n")
    git(fresh, "init", "-q", "-b", "master")
    git(fresh, "add", "-A")
    assert main(["init", str(fresh)]) == 0
    for root in (project, fresh):
        assert (root / LOCAL).read_text().endswith("import: project.yaml\n") and config_read(root)[1] == []
        seen = subprocess.run(["git", "status", "--porcelain", "-uall"], cwd=root, capture_output=True, text=True).stdout
        assert "local" not in seen and ".gitignore" not in seen
    assert ".lekalo14/project.yaml" in seen


def test_the_list_goes_there_and_back_and_keeps_the_rest(project):
    """Only the lines of the named paths change; a comment and the rule of a person stay, project.yaml is not touched."""
    start = '# ours\nimport: project.yaml\nignore:\n    - files: "docs/**"  # by hand\n      description: texts\n\ntimeout: 90\n'
    (project / LOCAL).write_text(start)
    assert ignored_write(project, ["src/old/", "src/new/a.py"], []) == []
    assert ignored(project) == ["src/old/**", "src/new/a.py", "docs/**"]
    assert ignored_write(project, ["src/old/"], []) == [] and len(ignored(project)) == 3
    assert ignored_write(project, [], ["src/new/a.py", "src/old/"]) == []
    assert (project / LOCAL).read_text() == start
    (project / LOCAL).unlink()
    assert ignored_write(project, ["src/old/"], []) == [] and ignored_write(project, [], ["src/old/"]) == []
    assert "ignore" not in (project / LOCAL).read_text()
    assert (project / ".lekalo14/project.yaml").read_text() == "format: 1\n"


def test_the_first_change_takes_the_shared_rules_along(project):
    """The local list goes instead of the shared one, so nothing of it is lost, and it can be emptied here."""
    (project / ".lekalo14/project.yaml").write_text(
        IGNORE + '  - files: ["a/**", "b/**"]\n    description: "two: at once"\n')
    assert ignored_write(project, ["src/new/"], []) == []
    assert ignored(project) == ["src/new/**", "src/old/**", "a/**"]
    assert [entry["description"] for entry in ignored_config(project)[0].ignore][2] == "two: at once"
    (project / LOCAL).unlink()
    (project / ".lekalo14/project.yaml").write_text(IGNORE)
    assert ignored_write(project, [], ["src/old/"]) == [] and ignored(project) == []
    assert ignored_write(project, ["src/new/"], []) == [] and ignored(project) == ["src/new/**"]


def test_minus_works_for_every_row_a_rule_hides(project):
    """For a folder that took its parent along, for one path of a list and for a wide pattern."""
    def rows():
        return [path for path, _why, own in ignored_rows(project, ignored_config(project)[0]) if own]
    (project / "docs/deep").mkdir(parents=True)
    (project / "docs/deep/a.md").write_text("x")
    assert ignored_write(project, ["docs/deep/"], []) == [] and rows() == ["docs/"]
    assert ignored_write(project, [], ["docs/"]) == [] and rows() == []
    (project / LOCAL).write_text('import: project.yaml\nignore:\n  - files: ["docs/**", "src/old/**"]\n    description: two\n')
    assert ignored_write(project, [], ["docs/"]) == [] and rows() == ["src/old/"]
    assert ignored_config(project)[0].ignore[0]["description"] == "two"
    (project / LOCAL).write_text('import: project.yaml\nignore:\n  - files: "**/*.md"\n    description: texts\n')
    assert ignored_write(project, [], ["docs/"]) == [] and rows() == []


def test_a_rule_for_a_folder_git_hides_from_within_is_on_the_map(project):
    """A folder whose every file git hides has nothing to read: its rule is shown all the same, and minus takes it back."""
    def rows():
        return [[path, own] for path, _why, own in ignored_rows(project, ignored_config(project)[0])]
    (project / "cache/local").mkdir(parents=True)
    (project / "cache/local/.gitignore").write_text("*\n")
    before = rows()
    assert ["cache/", 1] not in before and any(path.startswith("cache/") for path, _own in before)
    assert ignored_write(project, ["cache/"], []) == [] and sorted(rows()) == sorted(
        [one for one in before if not one[0].startswith("cache/")] + [["cache/", 1]])
    assert ignored_write(project, [], ["cache/"]) == [] and rows() == before
    (project / LOCAL).write_text('import: project.yaml\nignore:\n  - files: "gone/**"\n    description: no such folder\n')
    assert rows() == before


@pytest.mark.parametrize("add, remove", [(["src/*"], []), (["../x"], []), (["/etc/"], []), (['a"b'], []), ([], ["src/new/"])])
def test_a_path_the_list_cannot_hold_changes_nothing(project, add, remove):
    """A pattern, a way out of the project and a path without a rule of its own are named."""
    (project / LOCAL).write_text(LOCAL_IGNORE)
    assert len(ignored_write(project, add, remove)) == 1
    assert (project / LOCAL).read_text() == LOCAL_IGNORE


def test_the_flags_of_map_go_with_the_page(project, capsys):
    """`map --html --ignore` writes the list and the page; without --html it is refused."""
    assert main(["map", "--ignore", "src/old/"]) == 2
    assert main(["map", "--html", str(project), "--ignore", "src/old/"]) == 0
    page = (project / ".lekalo14/map.html").read_text()
    assert '"ignored":[["src/old/","chosen on the map",1]]' in page
    assert '"ignored_file":"project_local.yaml"' in page
    assert main(["map", "--html", str(project), "--read", "src/old/"]) == 0
    assert '"ignored":[]' in (project / ".lekalo14/map.html").read_text()
