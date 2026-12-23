"""Hand slips: the YAML reader and the pattern lint must say what to write."""
import subprocess
import warnings

from lekalo14 import lekalo14_check
from lekalo14.config import config_read



def warning_of(root, **kwargs):
    """Run the check API and return the warning text it emitted."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        lekalo14_check(root, **kwargs)
    return "\n".join(str(item.message) for item in caught)

def project(tmp_path, patterns, files=None, extra=None):
    """Create a git project with the given patterns and files."""
    root = tmp_path / "proj"
    root.mkdir(exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    for name, text in (files or {}).items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    folder = root / ".lekalo14"
    folder.mkdir(exist_ok=True)
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(patterns)
    for name, text in (extra or {}).items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base"],
                   cwd=root, check=True)
    return root


TOOL = """tool:
  description: Tools.
  files: "tools/{name}.py"
  comment:
    contain: "Search: *"
"""


def test_slip_01_quotes_forgotten_hash_after_value(tmp_path):
    """Slip 1: `text: # *` is an empty value, not a requirement."""
    root = project(tmp_path, TOOL.replace('contain: "Search: *"', "contain: # *"),
                   {"tools/x.py": "x = 1\n"})
    assert any("a value" in e and "#" in e for e in lekalo14_check(root))


def test_slip_02_list_item_that_reads_as_a_table(tmp_path):
    """Slip 2: `- Search: rows` is a table, not a line."""
    root = project(tmp_path, TOOL.replace('contain: "Search: *"',
                                          "contain:\n      - Search: rows"),
                   {"tools/x.py": "x = 1\n"})
    assert any("a line, not a table" in e or "quotes" in e for e in lekalo14_check(root))


def test_slip_03_same_key_twice(tmp_path):
    """Slip 3: the same key twice names both lines."""
    root = project(tmp_path, "tool:\n  description: First.\n  description: Second.\n"
                             "  files: 'tools/{name}.py'\n",
                   {"tools/x.py": "x = 1\n"})
    _c, errors = config_read(root)
    assert errors and "one value per key" in errors[0].expected and "line 2" in errors[0].fix


def test_slip_05_ignoring_a_folder_loses_its_checks(tmp_path):
    """Slip 5: ignoring a folder with files is a softening the ratchet names."""
    root = project(tmp_path, TOOL, {"tools/x.py": '"""Search: x\n"""\n'})
    (root / ".lekalo14/project.yaml").write_text(
        "format: 1\nignore:\n  - files: tools/**\n    description: ignored now\n")
    assert "ignore" in warning_of(root)


def test_attack_17_lists_not_lengths(tmp_path):
    """Attack 17: adding easy checks does not hide a lost one."""
    root = project(tmp_path, TOOL, {"tools/x.py": '"""Search: x\n"""\n'})
    root.joinpath(".lekalo14/patterns.yaml").write_text(
        "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n"
        + "".join(f"easy{i}:\n  description: Easy.\n  files: 'easy{i}/**'\n"
                  for i in range(20)))
    assert "Search: *" in warning_of(root)


def test_a_parser_fault_is_not_blamed_on_a_correct_line(tmp_path):
    """A trailing unclosed bracket names its own line with the parser's words and no advice."""
    patterns = """tool:
  description: Tool module.
  files: "app/{name}.py"
  comment:
    contain: "Search: *"
    not_contain: "TODO*"
  code:
    contain: "def *(*"
    not_contain: "print(*"
  text:
    not_contain: "*http://*"
  anywhere:
    not_contain: "*password=*"
  validators:
    - internal.value_found: {line: "Version: *", in: "**/*.py", as: 'version = "{value}"'}
    - internal.file_exists: {line: "Documentation: *", path: "docs/*/{value}.md"}
  junk: [
"""
    root = project(tmp_path, patterns, {"app/a.py": "x = 1\n"})
    joined = "\n".join(lekalo14_check(root))
    assert "patterns.yaml:16" not in joined
    assert "valid YAML:" in joined
    assert "write it as" not in joined and "Fix:" not in joined
