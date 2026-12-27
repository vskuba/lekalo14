"""The draft pipe: one step per file, in one list, over one draft."""
import ast
from pathlib import Path

from lekalo14 import drafts
from lekalo14.drafts import STEPS, propose_model
from lekalo14.drafts.base import Draft
from lekalo14.drafts import depth, excepts, generated, groups, names, prefix, rest

COMMON = {"__init__", "base", "sources"}
STEP_NAMES = ["generated", "groups", "rest", "names", "depth", "prefix", "excepts"]


def _draft(tmp_path, paths, patterns=None, all_paths=None):
    """A draft over the given paths, with the patterns already made if any."""
    return Draft(root=tmp_path, paths=list(paths),
                 all_paths=list(paths) if all_paths is None else list(all_paths),
                 patterns=[] if patterns is None else list(patterns))


def _pattern(name, path, files, lines=None, **extra):
    """One pattern dict as a step makes it, with empty lines and except by default."""
    pattern = {"name": name, "path": path, "paths": [] if path is None else [path],
               "files": list(files), "lines": [] if lines is None else lines,
               "except": [], "total": len(files)}
    pattern.update(extra)
    return pattern


def test_every_step_file_is_in_steps_in_order():
    """Every drafts file but the common ones is one step, in the pipe order."""
    folder = Path(drafts.__file__).parent
    files = {path.stem for path in folder.glob("*.py")} - COMMON
    assert files == set(STEP_NAMES)
    assert [step.__module__.rsplit(".", 1)[1] for step in STEPS] == STEP_NAMES


def test_every_step_gives_back_a_draft(tmp_path):
    """A step answers with the draft it was given, even with nothing to take."""
    for step in STEPS:
        draft = _draft(tmp_path, [])
        assert step(draft) is draft
        assert isinstance(step(draft), Draft)


def test_no_step_imports_another_step():
    """A step uses base or sources, never another step, so the pipe stays one way."""
    folder = Path(drafts.__file__).parent
    for name in STEP_NAMES:
        tree = ast.parse((folder / f"{name}.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level == 1:
                assert node.module not in STEP_NAMES, name
                assert not {alias.name for alias in node.names} & set(STEP_NAMES), name
            if isinstance(node, ast.Import):
                assert not {alias.name.split(".")[0] for alias in node.names} & set(STEP_NAMES), name


def test_taken_is_the_files_of_the_patterns_so_far(tmp_path):
    """Taken grows with the patterns made, without a hand-kept set."""
    draft = _draft(tmp_path, ["app/a.py", "app/b.py"])
    assert draft.taken == set()
    draft.patterns.append(_pattern("tool", "app/{name}.py", ["app/a.py"]))
    assert draft.taken == {"app/a.py"}


def test_generated_step_takes_a_folder_of_generated_names(tmp_path):
    """Hex, date and number names in one folder become one place pattern."""
    draft = _draft(tmp_path, ["data/0123456789abcdef.json", "data/2024-01-15.json",
                              "data/42.json"])
    assert generated.step(draft) is draft
    assert len(draft.patterns) == 1
    assert draft.patterns[0]["path"] == "data/{name}.json"
    assert draft.patterns[0]["files"] == sorted(draft.paths)


def test_groups_step_groups_files_alike_by_name_and_place(tmp_path):
    """Code and its test partner become two patterns, named after the code."""
    paths = [f"app/tools/tool_{name}.py" for name in "abc"]
    paths += [f"app/tools/tool_{name}_test.py" for name in "abc"]
    draft = _draft(tmp_path, sorted(paths))
    groups.step(draft)
    assert {pattern["name"] for pattern in draft.patterns} == {"tool", "tool_test"}
    assert draft.taken == set(paths)


def test_rest_step_collects_what_no_step_took(tmp_path):
    """What no pattern claimed becomes one `other` pattern, by name."""
    claimed = _pattern("tool", "app/{name}.py", ["app/a.py"])
    draft = _draft(tmp_path, ["app/a.py", "notes.md"], patterns=[claimed])
    rest.step(draft)
    assert draft.patterns[-1] == {"name": "other", "path": None, "paths": [],
                                  "files": ["notes.md"], "lines": [], "except": [],
                                  "total": 1}


def test_names_step_gives_no_name_twice(tmp_path):
    """A repeated name takes a number, and a taken number takes one too."""
    patterns = [_pattern("tool", "app/{name}.py", ["app/a.py"]),
                _pattern("tool", "app/other/{name}.py", ["app/other/a.py"]),
                _pattern("tool_2", "app/other2/{name}.py", ["app/other2/a.py"])]
    draft = _draft(tmp_path, [], patterns=patterns)
    names.step(draft)
    assert [pattern["name"] for pattern in draft.patterns] == ["tool", "tool_2", "tool_2_2"]


def test_names_step_leaves_the_names_lekalo14_keeps_for_itself(tmp_path):
    """A project full of repositories can start: its pattern is not the system one, nor the word import."""
    draft = _draft(tmp_path, [], [_pattern(name, f"{name}/*.js", [f"{name}/a.js"])
                                  for name in ("import", "repository", "package", "repository", "page")])
    names.step(draft)
    assert [one["name"] for one in draft.patterns] == ["import_file", "repository_file", "package_file",
                                                       "repository_file_2", "page"]


def test_depth_step_joins_patterns_one_folder_deeper(tmp_path):
    """The same pages one folder deeper join one pattern with both paths."""
    patterns = [_pattern("doc", "app/docs/{name}.md", ["app/docs/a.md"]),
                _pattern("doc", "app/docs/topic/{name}.md", ["app/docs/topic/a.md"])]
    draft = _draft(tmp_path, [], patterns=patterns)
    depth.step(draft)
    assert len(draft.patterns) == 1
    assert set(draft.patterns[0]["paths"]) == {"app/docs/{name}.md", "app/docs/topic/{name}.md"}
    assert draft.patterns[0]["files"] == ["app/docs/a.md", "app/docs/topic/a.md"]


def test_prefix_step_joins_line_free_patterns_under_one_parent(tmp_path):
    """Line-free patterns under one fixed parent become one place pattern."""
    patterns = [_pattern("lib", "pkg/static/vendor/lib/{name}.js", ["pkg/static/vendor/lib/a.js"]),
                _pattern("lib", "pkg/static/vendor/lib/{name}.css", ["pkg/static/vendor/lib/a.css"])]
    draft = _draft(tmp_path, [], patterns=patterns)
    prefix.step(draft)
    assert len(draft.patterns) == 1
    assert draft.patterns[0]["path"] == "pkg/static/vendor/lib/**"
    assert draft.patterns[0]["files"] == ["pkg/static/vendor/lib/a.css",
                                          "pkg/static/vendor/lib/a.js"]


def test_excepts_step_adds_the_short_except_for_a_test_partner(tmp_path):
    """A code pattern excepts its test partner as one short path."""
    code = _pattern("tool", "tools/{name}.py", [f"tools/{name}.py" for name in "abcd"])
    test = _pattern("tool_test", "tools/{name}_test.py",
                    [f"tools/{name}_test.py" for name in "abcd"])
    paths = code["files"] + test["files"]
    draft = _draft(tmp_path, sorted(paths), patterns=[code, test], all_paths=sorted(paths))
    excepts.step(draft)
    assert code["except"] == ["tools/*_test.py"]
