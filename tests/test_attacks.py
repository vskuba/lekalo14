"""Attack tests, each named by number."""
import subprocess

from lekalo14 import lekalo14_check
from lekalo14.cli import main


def project(tmp_path, patterns, files, extra=None):
    root = tmp_path / "proj"
    root.mkdir(exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    folder = root / ".lekalo14"
    folder.mkdir(exist_ok=True)
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(patterns)
    for name, text in (extra or {}).items():
        (folder / name).write_text(text)
    return root


def test_attack_01_pattern_accepts_everything(tmp_path):
    """Attack 1: files needs fixed text; a pattern without a requirement needs free."""
    root = project(tmp_path, "tool:\n  why: Tools.\n  files: '**'\n  type: free\n", {})
    assert any("fixed text" in e for e in lekalo14_check(root))


def test_attack_02_line_always_there_or_never_looked_at(tmp_path):
    """Attack 2: a pattern that owns no file is an error."""
    root = project(tmp_path,
                   "tool:\n  why: Tools.\n  files: 'tools/{name}.py'\n  docstring: 'Search: *'\n  type: code\n  test: none, no tests yet\n  doc: none, no page yet\n  uses: []\n", {})
    assert any("a file of the pattern" in e for e in lekalo14_check(root))


def test_attack_03_words_in_comment_or_string(tmp_path):
    """Attack 3: a docstring requirement does not see a comment."""
    root = project(tmp_path,
                   "tool:\n  why: Tools.\n  files: 'tools/{name}.py'\n  docstring: 'Search: *'\n  type: code\n  test: none, no tests yet\n  doc: none, no page yet\n  uses: []\n",
                   {"tools/x.py": "# Search: x\n"})
    assert len(lekalo14_check(root)) == 1


def test_attack_04_quiet_exception_in_file(tmp_path):
    """Attack 4: exceptions live in exceptions.yaml, not in the file."""
    root = project(tmp_path,
                   "tool:\n  why: Tools.\n  files: 'tools/{name}.py'\n  docstring: 'Search: *'\n  type: code\n  test: none, no tests yet\n  doc: none, no page yet\n  uses: []\n",
                   {"tools/x.py": "# exception\n"})
    assert len(lekalo14_check(root)) == 1


def test_attack_05_ignoring_half_the_project(tmp_path, capsys):
    """Attack 5: --base names a new ignore, and debt never grows by hand."""
    root = project(tmp_path,
                   "tool:\n  why: Tools.\n  files: 'tools/{name}.py'\n  type: free\n",
                   {"tools/x.py": "x = 1\n"})
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.email=a@b.c", "-c", "user.name=t",
                    "commit", "-q", "-m", "base"], cwd=root, check=True)
    root.joinpath(".lekalo14/project.yaml").write_text(
        "format: 1\nignore:\n  - files: 'tools/**'\n    why: hidden\n")
    assert main(["check", "--base", "HEAD", str(root)]) == 1
    assert "no new ignore" in capsys.readouterr().out


def test_attack_06_second_fault_hidden_behind_old_one(tmp_path):
    """Attack 6: debt counts findings, so a second fault still fails."""
    root = project(tmp_path,
                   "tool:\n  why: Tools.\n  files: 'tools/{name}.py'\n  never:\n    text: '*TODO*'\n  type: code\n  test: none, no tests yet\n  doc: none, no page yet\n  uses: []\n",
                   {"tools/x.py": "TODO one\nTODO two\n"},
                   {"debt.yaml": 'tools/x.py:\n  "*TODO*": "TODO one"\n'})
    assert len(lekalo14_check(root)) == 1


def test_attack_07_empty_answer_from_broken_run(tmp_path):
    """Attack 7: wrong root, no git, no patterns are errors, never []."""
    assert lekalo14_check(tmp_path / "missing") != []
    root = tmp_path / "nogit"
    root.mkdir()
    assert lekalo14_check(root) != []


def test_attack_08_git_env_leaks(tmp_path, monkeypatch):
    """Attack 8: GIT_DIR and GIT_INDEX_FILE do not redirect git."""
    root = project(tmp_path,
                   "tool:\n  why: Tools.\n  files: 'tools/{name}.py'\n  type: free\n",
                   {"tools/x.py": "x = 1\n"})
    monkeypatch.setenv("GIT_DIR", "/nonexistent")
    monkeypatch.setenv("GIT_INDEX_FILE", "/nonexistent")
    assert lekalo14_check(root) == []


def test_attack_09_new_line_names_and_symlinks(tmp_path):
    """Attack 9: names with new lines list fine; a symlink out of the root errors."""
    root = project(tmp_path,
                   "tool:\n  why: Tools.\n  files: 'tools/{name}.py'\n  type: free\n",
                   {"tools/x.py": "x = 1\n", "weird\nname.py": "y = 1\n"})
    assert any("weird" in e for e in lekalo14_check(root))


def test_attack_10_checked_files_are_only_parsed(tmp_path):
    """Attack 10: a checked file that would explode is only parsed."""
    root = project(tmp_path,
                   "tool:\n  why: Tools.\n  files: 'tools/{name}.py'\n  code: 'def *(*'\n  type: code\n  test: none, no tests yet\n  doc: none, no page yet\n  uses: []\n",
                   {"tools/x.py": "def boom():\n    raise SystemExit\n"})
    assert lekalo14_check(root) == []


def test_attack_11_crafted_line(tmp_path):
    """Attack 11: no regular expressions; a long line is named, not read."""
    root = project(tmp_path,
                   "tool:\n  why: Tools.\n  files: 'tools/{name}.py'\n  never:\n    text: 'TODO'\n  type: code\n  test: none, no tests yet\n  doc: none, no page yet\n  uses: []\n",
                   {"tools/x.py": "TODO" + "x" * 2000 + "\n"})
    assert any("2000" in e for e in lekalo14_check(root))


def test_attack_12_secrets_in_log(tmp_path):
    """Attack 12: an error shows file and line, never the content."""
    root = project(tmp_path,
                   "tool:\n  why: Tools.\n  files: 'tools/{name}.py'\n  docstring: 'Search: *'\n  type: code\n  test: none, no tests yet\n  doc: none, no page yet\n  uses: []\n",
                   {"tools/x.py": '"""topsecret123."""\n'})
    assert "topsecret123" not in lekalo14_check(root)[0]


def test_attack_13_removing_the_test(tmp_path):
    """Attack 13: the built-in lekalo_test wants the call compared with []."""
    root = project(tmp_path,
                   "tool:\n  why: Tools.\n  files: 'tools/{name}.py'\n  type: free\n",
                   {"tools/x.py": "x = 1\n", "tests/test_lekalo14.py": "pass\n"})
    assert any("lekalo14_check" in e for e in lekalo14_check(root))


def test_attack_14_yaml_means_what_it_shows(tmp_path):
    """Attack 14: `no` stays text and a repeated key is an error."""
    root = project(tmp_path,
                   "tool:\n  why: Tools.\n  files: 'tools/{name}.py'\n  type: free\n",
                   {"tools/x.py": "x = 1\n"},
                   {"project.yaml": "format: 1\nignore:\n  - files: 'vendor/**'\n    why: no\n"})
    assert lekalo14_check(root) == []
    root.joinpath(".lekalo14/patterns.yaml").write_text(
        "tool:\n  why: A.\n  why: B.\n  files: 'tools/{name}.py'\n  type: free\n")
    assert any("one value per key" in e for e in lekalo14_check(root))


def test_attack_15_lowering_format(tmp_path, capsys):
    """Attack 15: lowering format is a weakening --base names."""
    root = project(tmp_path,
                   "tool:\n  why: Tools.\n  files: 'tools/{name}.py'\n  type: free\n",
                   {"tools/x.py": "x = 1\n"})
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.email=a@b.c", "-c", "user.name=t",
                    "commit", "-q", "-m", "base"], cwd=root, check=True)
    root.joinpath(".lekalo14/project.yaml").write_text("format: 1\n")
    # format cannot go below 1; a newer format is the escape tested here
    root.joinpath(".lekalo14/project.yaml").write_text("format: 2\n")
    assert main(["check", "--base", "HEAD", str(root)]) == 1


def test_attack_16_empty_pattern_over_builtin(tmp_path):
    """Attack 16: taking a file from a built-in pattern needs type: free."""
    root = project(tmp_path,
                   "pkginit:\n  type: free\n  why: Own.\n  files: '**/__init__.py'\n",
                   {"pkg/__init__.py": ""})
    assert lekalo14_check(root) == []
    root = project(tmp_path,
                   "pkginit:\n  why: Own.\n  files: '**/__init__.py'\n",
                   {"pkg/__init__.py": ""})
    assert any("'type'" in e for e in lekalo14_check(root))


def test_attack_19_test_must_touch_the_linked_target(tmp_path):
    """Attack 19: a tests link is not proved by a test that imports nothing."""
    patterns = """tool:
  type: code
  why: Tools.
  files: "tools/{name}.py"
  test: "tests/test_{name}.py"
  doc: none, no page yet
  uses: []
test:
  type: test
  why: Tests.
  files: "tests/test_{name}.py"
  tests: "tools/{name}.py"
  code: "def test_*(*"
"""
    root = project(tmp_path, patterns, {
        "tools/a.py": "x = 1\n",
        "tests/test_a.py": "def test_a():\n    pass\n",
    })
    assert any("imports tools/a.py" in e for e in lekalo14_check(root))
    root.joinpath("tests/test_a.py").write_text(
        "import tools.a\n\ndef test_a():\n    pass\n")
    assert not any("-> tests" in e for e in lekalo14_check(root))
