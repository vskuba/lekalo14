"""Design patterns: the files that stand together, their copies and the lock."""
import re
import subprocess
from types import SimpleNamespace

import pytest

from lekalo14.cli import main
from lekalo14.config import config_read
from lekalo14.ratchet import ratchet_result

PATTERNS = '''manager:
  description: Talks to the provider
  files: "pay/{provider}/Api/Manager.php"
builder:
  description: Builds one request
  files: "pay/{provider}/Api/{name}Builder.php"
callback:
  description: Receives the answer
  files: "pay/{provider}/Callback.php"
redirect:
  description: Meets the client
  files: "pay/{provider}/Redirect.php"
errors:
  description: Our names of the errors
  files: "pay/{provider}/Errors.php"
base:
  description: The common classes
  files: "base/*.php"
'''
DESIGN = '''api:
  description: Talks to the provider
  kind: gateway
  patterns: [manager, builder+]
integration:
  description: One provider
  kind: adapter
  patterns: [api, callback | redirect, errors]
'''
TREE = """\
integration: One provider
  adapter, a known pattern: turns one interface into the one the caller expects
  api: Talks to the provider
    gateway, a known pattern: wraps access to an outside system in one object
    manager    pay/{provider}/Api/Manager.php
    builder+   pay/{provider}/Api/{name}Builder.php
  callback     pay/{provider}/Callback.php
  or redirect  pay/{provider}/Redirect.php
  errors       pay/{provider}/Errors.php
"""
FILES = {
    "pay/One/Api/Manager.php": "namespace Pay\\One\\Api;\nuse Base\\Common;\nclass Manager extends Common {\n  function a() { return new CardBuilder(); }\n}\n",
    "pay/One/Api/CardBuilder.php": "namespace Pay\\One\\Api;\nuse Base\\Common;\nclass CardBuilder extends Common {}\n",
    "pay/One/Callback.php": "namespace Pay\\One;\nuse Pay\\One\\Api\\Manager;\nclass Callback { function a(Manager $m) {} }\n",
    "pay/One/Errors.php": "namespace Pay\\One;\nclass Errors {}\n",
    "base/Common.php": "namespace Base;\nclass Common {}\n",
}


def test_a_whole_copy_passes(tmp_path):
    """Every file of the list stands as often as the list says."""
    assert _errors(_project(tmp_path)) == []


def test_a_missing_role_names_the_file_to_create(tmp_path):
    """One file of a new copy is enough to learn all the others, through a nested pattern too."""
    root = _project(tmp_path, {"pay/Two/Errors.php": "namespace Pay\\Two;\nclass Errors {}\n"})
    assert _errors(root) == [
        "pay/Two/Api/Manager.php:1  api needs manager: create this file (Talks to the provider)",
        "pay/Two/Api/{name}Builder.php:1  api needs builder: create this file (Builds one request)",
        "pay/Two/Callback.php:1  integration needs one of callback | redirect: "
        "create this file or another of them (Receives the answer)"]


def test_two_copies_of_a_nested_design_are_reported_not_crashed(tmp_path):
    """A nested design role that stands twice names outer, not a crash in _whose."""
    patterns = """a:
  description: A
  files: "shop/{x}/{y}/a.py"
b:
  description: B
  files: "shop/{y}/b.py"
c:
  description: C
  files: "shop/{x}/c.py"
"""
    design = """inner:
  description: Inner
  kind: custom
  patterns: [a, b]
outer:
  description: Outer
  kind: custom
  patterns: [inner, c]
"""
    files = {"shop/x1/y1/a.py": "a\n", "shop/x1/y2/a.py": "a\n",
             "shop/y1/b.py": "b\n", "shop/y2/b.py": "b\n",
             "shop/x1/c.py": "c\n"}
    root = _project(tmp_path, files, design=design, patterns=patterns, clean=True)
    from lekalo14.report import check_outcome
    errors = [str(error) for error in check_outcome(root).errors]
    assert any("outer has one inner" in error for error in errors), errors


def test_one_of_two_roles_is_enough_and_both_may_stand(tmp_path):
    """`a | b` asks for at least one of them."""
    redirect = {"pay/One/Redirect.php": "namespace Pay\\One;\nclass Redirect {}\n"}
    assert _errors(_project(tmp_path / "both", redirect)) == []
    assert _errors(_project(tmp_path / "other", {**redirect, "pay/One/Callback.php": None})) == []


@pytest.mark.parametrize("mark, count, wrong", [
    ("", 0, True), ("", 1, False), ("", 2, True), ("?", 0, False), ("?", 1, False), ("?", 2, True),
    ("+", 0, True), ("+", 2, False), ("*", 0, False), ("*", 2, False)])
def test_the_marks_count_the_files(tmp_path, mark, count, wrong):
    """No mark is one, `?` at most one, `+` at least one, `*` any number."""
    files = {"pay/One/Api/CardBuilder.php": None, "pay/One/Api/Manager.php": "class Manager {}\n"}
    files.update({f"pay/One/Api/B{number}Builder.php": f"class B{number}Builder {{}}\n" for number in range(count)})
    root = _project(tmp_path, files, DESIGN.replace("builder+", f"builder{mark}"))
    assert bool(_errors(root)) is wrong


@pytest.mark.parametrize("place", ["pay/design.yaml", "design.yaml"])
def test_import_works_in_design_patterns(tmp_path, place):
    """The same `import`, in a folder and beside the main file; a file nobody reads is an error."""
    root = _project(tmp_path, design=f"import:\n  - {place}\n")
    (root / ".lekalo14" / place).parent.mkdir(exist_ok=True)
    (root / ".lekalo14" / place).write_text(_column(DESIGN))
    _commit(root)
    assert _errors(root) == [] and set(config_read(root)[0].designs) == {"api", "integration"}
    (root / ".lekalo14/design_patterns.yaml").unlink()
    assert any("nobody reads it" in str(error) for error in config_read(root)[1])


def test_rules_hidden_in_comments_are_lost(tmp_path):
    """A file with nothing but comments is an empty one, and the lock sees what is gone."""
    root = _project(tmp_path)
    path = root / ".lekalo14/design_patterns.yaml"
    path.write_text("".join(f"# {line}\n" for line in path.read_text().splitlines()))
    assert _errors(root) == []
    losses = str(ratchet_result(root, "HEAD").losses)
    assert "integration is gone" in losses and "api is gone" in losses


def test_the_example_of_init_is_right(tmp_path):
    """Without the "#" the example names only patterns a person still has to write."""
    from lekalo14.propose import propose_files
    text = propose_files(tmp_path)[".lekalo14/design_patterns.yaml"]
    example = re.sub(r"(?m)^# ?", "", text.split("#\n", 1)[1]).rsplit("\n\n", 1)[0]
    root = tmp_path / "project"
    (root / ".lekalo14").mkdir(parents=True)
    names = ("sender", "template", "webhook", "polling", "settings", "router")
    (root / ".lekalo14/project.yaml").write_text("format: 1\n")
    (root / ".lekalo14/patterns.yaml").write_text("".join(
        f"{name}:\n  description: One {name}\n  files: \"channels/{{channel}}/{name}.py\"\n" for name in names))
    (root / ".lekalo14/design_patterns.yaml").write_text(example)
    config, errors = config_read(root)
    assert errors == [] and set(config.designs) == {"channel", "messenger"}


def test_every_file_is_compared_once_and_not_once_for_each_copy(tmp_path):
    """Ten times more copies are ten times more work, not a hundred."""
    from lekalo14 import design
    config = config_read(_project(tmp_path))[0]
    reads = []

    class Captures(dict):
        """The gaps of one file; it counts how often it is asked."""

        def __getitem__(self, key):
            reads.append(key)
            return super().__getitem__(key)

    def work(copies):
        reads.clear()
        infos = [SimpleNamespace(path=f"pay/P{number}/{file}", matches=[(name, Captures(provider=f"P{number}", name="x"))])
                 for number in range(copies)
                 for name, file in (("manager", "Api/Manager.php"), ("builder", "Api/xBuilder.php"),
                                    ("callback", "Callback.php"), ("errors", "Errors.php"))]
        assert design.design_errors(infos, config) == []
        return len(reads)

    assert work(300) == 10 * work(30)


def test_the_code_of_consent_fits_one_change_only(tmp_path):
    """A permission for one softer line does not pass another."""
    root = _project(tmp_path)
    codes = set()
    for new in (", errors?]", ", errors*]", "]"):
        (root / ".lekalo14/design_patterns.yaml").write_text(_column(DESIGN.replace(", errors]", new)))
        codes.add(ratchet_result(root, "HEAD").code)
    assert len(codes) == 3 and None not in codes


def test_debt_and_exceptions_know_the_errors(tmp_path):
    """An old project begins with its debt, also for a file that does not exist yet."""
    root = _project(tmp_path, {"pay/One/Errors.php": None})
    assert _errors(root) != []
    (root / ".lekalo14/exceptions.yaml").write_text(
        'pay/One/Errors.php:\n  "needs errors": the provider has none\n')
    assert _errors(root) == []


def test_map_says_the_design_pattern_of_a_file(tmp_path, capsys, monkeypatch):
    """The answer for a file that is still to be written."""
    root = _project(tmp_path)
    monkeypatch.chdir(root)
    assert main(["map", "pay/New/Callback.php"]) == 0
    shown = capsys.readouterr().out
    assert "part of: integration" in shown


def test_map_shows_a_design_pattern_as_a_tree(tmp_path, capsys, monkeypatch):
    """Nested patterns, marks, a choice and the paths, before any file exists."""
    root = _project(tmp_path, clean=True)
    monkeypatch.chdir(root)
    assert main(["map", "integration"]) == 0
    assert capsys.readouterr().out == TREE
    assert main(["map"]) == 0
    assert "shows a design pattern as a tree: api, integration" in capsys.readouterr().out


@pytest.mark.parametrize("old, new, word", [
    (", errors]", ", eror]", "eror is no pattern"),
    (", errors]", ", errors!]", "'errors!' cannot stand in the list"),
    (", errors]", ", errors? | base]", "cannot stand in the list"),
    (", errors]", ", errors, callback]", "names a pattern twice"),
    ("  description: One provider\n", "", "needs a description, a kind and a list of patterns"),
    ("description: One provider\n", "description: One provider\n  use: [a]\n", "and nothing else"),
    ("[api, callback | redirect, errors]", "[]", "needs a description, a kind and a list of patterns"),
    ("builder+]", "builder+, integration]", "contains itself"),
    ("integration:", "manager:", "cannot name a design pattern"),
])
def test_a_wrong_line_is_an_error_with_its_place(tmp_path, old, new, word):
    """Nothing in the file is passed over in silence."""
    root = _project(tmp_path, design=DESIGN.replace(old, new))
    errors = [str(error) for error in config_read(root)[1]]
    assert any(word in error and error.startswith(".lekalo14/design_patterns.yaml:") for error in errors), errors


@pytest.mark.parametrize("old, new, lost", [
    (", errors]", ", errors?]", ["integration: errors is no longer needed"]),
    (", errors]", "]", ["integration: errors is no longer in the list"]),
    ("builder+", "builder*", ["api: builder is no longer needed"]),
    ("manager,", "manager+,", ["api: manager may stand more than once"]),
    ("callback | redirect, errors", "callback | redirect | errors",
     ["integration: callback | redirect is no longer needed", "integration: errors is no longer needed"]),
    ("[api,", "[api?,", ["integration: builder is no longer needed", "integration: manager is no longer needed"]),
    (", errors]", ", errors, base*]", ["integration: its copies are no longer told apart by provider"]),
    ("integration:", "other_name:", None),
])
def test_a_softer_design_is_a_loss(tmp_path, old, new, lost):
    """Every way to demand less stops the deploy; another name alone demands the same."""
    assert _losses(tmp_path, DESIGN.replace(old, new)) == [f"design pattern {one}" for one in lost or []]


@pytest.mark.parametrize("old, new", [
    ("callback | redirect", "callback, redirect?"),
    ("One provider", "A provider"),
    ("builder+", "builder"),
    ("[api, ", "[manager, builder+, "),
])
def test_a_stricter_or_equal_design_is_no_loss(tmp_path, old, new):
    """More demands, other words and a nested pattern written flat ask nobody."""
    design = DESIGN.replace(old, new)
    assert _losses(tmp_path, design[design.index("integration:"):] if "manager" in new else design) == []


def test_a_design_pattern_that_is_gone_is_a_loss(tmp_path):
    """Its files need nothing any more."""
    assert _losses(tmp_path, DESIGN[:DESIGN.index("integration:")]) == ["design pattern integration is gone"]


def test_patterns_without_a_common_gap_make_one_copy(tmp_path):
    """A Strategy stands once in the project."""
    patterns = '''strategy:
  description: What every strategy can do
  files: "shop/strategy.py"
price:
  description: One way to count a price
  files: "shop/{name}_price.py"
'''
    design = "prices:\n  description: One task done in several ways\n  kind: strategy\n  patterns: [strategy, price+]\n"
    root = _project(tmp_path, {"shop/day_price.py": "x = 1\n"}, design, patterns, clean=True)
    assert _errors(root) == ["shop/strategy.py:1  prices needs strategy: create this file "
                             "(What every strategy can do)"]


def test_the_errors_of_one_copy_stand_together(tmp_path, capsys):
    """The folder is said once; the tests still get every error as one complete line."""
    second = PATTERNS.replace('"pay/{provider}/Callback.php"', '["pay/{provider}/Callback.php", "pay/{provider}/Back.php"]')
    root = _project(tmp_path, {"pay/Two/Api/Manager.php": "class Manager {}\n", "pay/One/Back.php": "class Back {}\n"},
                    patterns=second)
    main(["check", str(root)])
    shown = capsys.readouterr().out.split("\n\n", 1)[1]
    assert shown.startswith("""integration One, fix this file in pay/One/:
    Callback.php:1  callback is already pay/One/Back.php: remove one

integration Two, create these files in pay/Two/:
    {name} is a name you choose

    Api/{name}Builder.php  Builds one request
    Callback.php           Receives the answer
    or Redirect.php        Meets the client
    Errors.php             Our names of the errors
"""), shown
    assert len(_errors(root)) == 4


def test_every_error_is_shown_however_many(tmp_path):
    """Nobody should correct a dozen files to learn of the next one."""
    files = {f"pay/P{number}/Errors.php": "class Errors {}\n" for number in range(15)}
    root = _project(tmp_path, files, DESIGN.replace("[api, callback | redirect,", "[api?, callback,"))
    path = root / ".lekalo14/design_patterns.yaml"
    path.write_text(path.read_text().replace("- callback\n", "- callback?\n"))
    shown = "\n".join(ratchet_result(root, "HEAD").broken)
    assert shown.count("create this file in") == 15 and " more" not in shown


def _column(design):
    """The lists of a short text written one name on a line: YAML takes no `?` inside brackets."""
    return re.sub(r"(?m)^  patterns: \[(.+)\]$",
                  lambda found: "  patterns:\n    - " + found[1].replace(", ", "\n    - "), design)


def _project(root, files=None, design=DESIGN, patterns=PATTERNS, clean=False):
    """A committed project; None as a text leaves the file out."""
    texts = {**({} if clean else FILES), **(files or {}), ".lekalo14/project.yaml": "format: 1\n",
             ".lekalo14/patterns.yaml": patterns, ".lekalo14/design_patterns.yaml": _column(design)}
    for path, text in texts.items():
        if text is not None:
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            head = "<?php\n" if path.endswith(".php") else ""
            (root / path).write_text(head.strip() + (" " if head else "") + text)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    _commit(root)
    return root


def _commit(root):
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-qm", "all"], cwd=root, check=True)


def _errors(root):
    from lekalo14 import lekalo14_check
    return lekalo14_check(root)


def _losses(root, design):
    root = _project(root)
    (root / ".lekalo14/design_patterns.yaml").write_text(_column(design))
    assert config_read(root)[1] == []
    return [loss.detail for loss in ratchet_result(root, "HEAD").losses]
