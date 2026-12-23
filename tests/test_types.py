"""Types: demanded fields, none with a reason, TODO in soft and strict."""
import subprocess

from lekalo14 import lekalo14_check
from lekalo14.config import config_read


def project(tmp_path, patterns, files=None):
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
    return root


def test_type_is_required_and_demanded_fields_follow(tmp_path):
    """No type is an error; code without test, doc and uses is an error."""
    root = project(tmp_path, "tool:\n  why: Tools.\n  files: 'tools/{name}.py'\n")
    _c, errors = config_read(root)
    assert any("type" in e.expected for e in errors)
    root = project(tmp_path, "tool:\n  type: code\n  why: Tools.\n  files: 'tools/{name}.py'\n")
    _c, errors = config_read(root)
    assert {"the 'test' field of type code", "the 'doc' field of type code",
            "the 'uses' field of type code"} <= {e.expected for e in errors}


def test_none_needs_a_reason_and_todo_is_soft(tmp_path):
    """`none, <reason>` answers a field; a TODO reason is advice in soft."""
    root = project(tmp_path,
                   "tool:\n  type: code\n  why: Tools.\n  files: 'tools/{name}.py'\n"
                   "  test: none, TODO\n  doc: none, no page yet\n  uses: []\n",
                   {"tools/x.py": "x = 1\n"})
    assert lekalo14_check(root) == []
    assert any("not TODO" in e for e in lekalo14_check(root, profile="strict"))


def test_free_yes_is_gone_and_builtin_names_stay(tmp_path):
    """`free: yes` is unknown; a project cannot replace lekalo or page."""
    root = project(tmp_path, "tool:\n  type: free\n  why: Tools.\n"
                             "  files: 'tools/{name}.py'\n  free: yes\n",
                   {"tools/x.py": "x = 1\n"})
    assert any("'free'" in e or "did you mean" in e for e in lekalo14_check(root))
    root = project(tmp_path, "lekalo:\n  type: free\n  why: Mine.\n  files: 'tools/{name}.py'\n",
                   {"tools/x.py": "x = 1\n"})
    assert any("stays" in e for e in lekalo14_check(root))
