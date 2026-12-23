"""docs/attacks.md: every slip, and attacks 17 and 18, by number."""
import subprocess

from lekalo14 import lekalo14_check
from lekalo14.config import config_read


def project(tmp_path, patterns, files=None, extra=None):
    root = tmp_path / "proj"
    root.mkdir(exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    for name, text in (files or {}).items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    folder = root / ".lekako14" if False else root / ".lekalo14"
    folder.mkdir(exist_ok=True)
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(patterns)
    for name, text in (extra or {}).items():
        (folder / name).write_text(text)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base"],
                   cwd=root, check=True)
    return root


TOOL = """tool:
  type: code
  why: Tools.
  files: "tools/{name}.py"
  docstring: "Search: *"
  test: none, no tests yet
  doc: none, no page yet
  uses: []
"""


def test_slip_01_quotes_forgotten_hash_after_value(tmp_path):
    """Slip 1: `text: # *` is an empty value, not a requirement."""
    root = project(tmp_path, TOOL.replace('docstring: "Search: *"', "text: # *"),
                   {"tools/x.py": "x = 1\n"})
    assert any("a value" in e and "#" in e for e in lekalo14_check(root))


def test_slip_02_list_item_that_reads_as_a_table(tmp_path):
    """Slip 2: `- Search: rows` is a table, not a line."""
    root = project(tmp_path, TOOL.replace('docstring: "Search: *"',
                                          "docstring:\n  - Search: rows"),
                   {"tools/x.py": "x = 1\n"})
    assert any("a value before the #" in e or "quotes" in e or "a line" in e
               for e in lekalo14_check(root))


def test_slip_03_same_key_twice(tmp_path):
    """Slip 3: the same key twice names both lines."""
    root = project(tmp_path, "tool:\n  type: code\n  why: First.\n  why: Second.\n"
                             "  files: 'tools/{name}.py'\n",
                   {"tools/x.py": "x = 1\n"})
    _c, errors = config_read(root)
    assert errors and "one value per key" in errors[0].expected and "line 3" in errors[0].fix


def test_slip_04_gap_misspelt_in_a_link(tmp_path):
    """Slip 4: `{pgae}` in a link can never be filled; step 2 says so."""
    root = project(tmp_path, TOOL,
                   {"tools/x.py": '"""Search: x\n"""\n'},
                   {"links.yaml": "tool -> doc: docs/{pgae}.md\n"})
    _c, errors = config_read(root)
    assert any("'pgae'" in e.expected for e in errors)


def test_slip_05_file_moved_into_a_free_place(tmp_path):
    """Slip 5 / attack 18: moving a file to a free place loses its checks."""
    root = project(tmp_path, TOOL + "freeplace:\n  type: free\n  why: Free.\n  files: 'free/**'\n",
                   {"tools/x.py": '"""Search: x\n"""\n'})
    root.joinpath("free").mkdir(exist_ok=True)
    subprocess.run(["git", "mv", "tools/x.py", "free/x.py"], cwd=root, check=True)
    assert any("docstring" in e for e in lekalo14_check(root))


def test_slip_06_case_in_names(tmp_path):
    """Slip 6: `Docs/x.md` for `docs/x.md` is not the same name."""
    root = project(tmp_path, TOOL,
                   {"tools/x.py": '"""Search: x\n"""\n', "Docs/x.md": "# x\n"},
                   {"links.yaml": "tool -> doc: docs/{name}.md\n"})
    assert any("docs/x.md" in e for e in lekalo14_check(root))


def test_attack_17_lists_not_lengths(tmp_path):
    """Attack 17: adding easy checks does not hide a lost one."""
    root = project(tmp_path, TOOL, {"tools/x.py": '"""Search: x\n"""\n'})
    root.joinpath(".lekalo14/patterns.yaml").write_text(
        "tool:\n  type: free\n  why: Tools.\n  files: 'tools/{name}.py'\n"
        + "".join(f"easy{i}:\n  type: free\n  why: Easy.\n  files: 'easy{i}/**'\n"
                  for i in range(20)))
    errors = lekalo14_check(root)
    assert any("docstring" in e for e in errors)


def test_slip_07_path_too_loose(tmp_path):
    """Slip 7: a path too loose is advice with the tighter path."""
    root = project(tmp_path, TOOL.replace('files: "tools/{name}.py"', 'files: "**/*.py"'),
                   {"tools/x.py": '"""Search: x\n"""\n'})
    assert any("tighter path" in e for e in lekalo14_check(root, profile="strict"))
    assert not any("tighter path" in e for e in lekalo14_check(root))
