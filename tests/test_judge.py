"""The fixed-text shortcut: same answers as scanning, without taking the file apart."""
from lekalo14.files import FileInfo
from lekalo14.gaps import gaps_line
from lekalo14.judge import _judge_one, _validator_workers
from lekalo14.view import fixed_segment
from lekalo14.view import Cache


def _req(place, raw, never=False):
    return {"place": place, "gap": gaps_line(raw), "never": never, "line": 1}


def _judge(tmp_path, rel, text, place, raw, never=False):
    target = tmp_path / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    info = FileInfo(path=rel, text=text)
    return _judge_one(tmp_path, info, {"name": "tool"}, _req(place, raw, never),
                      Cache())


def test_shortcut_matches_scanning_for_all_places(tmp_path):
    """Absent fixed text: contain fails and not_contain passes, in every place."""
    text = '"""Search: rows\n"""\ndef real():\n    pass\n'
    for place in ("comment", "code", "text", "anywhere"):
        errors, hit, stop = _judge(tmp_path, "tools/x.py", text, place, "TODO*", True)
        assert errors == [] and not hit and not stop, place
        errors, hit, stop = _judge(tmp_path, "tools/x.py", text, place, "ZZZ*", False)
        assert len(errors) == 1 and "add the line" in errors[0].fix, place
    # present fixed text still finds the line
    errors, _hit, _stop = _judge(tmp_path, "tools/x.py", text, "comment", "Search: *", False)
    assert errors == []
    errors, _hit, _stop = _judge(tmp_path, "tools/x.py", text, "code", "def *(*", False)
    assert errors == []


def test_shortcut_keeps_the_take_apart_error(tmp_path):
    """A file that cannot be taken apart still gives its own error."""
    text = 'def broken(:\n    pass\n'
    errors, _hit, stop = _judge(tmp_path, "tools/x.py", text, "code", "def *(*", False)
    assert errors and stop, errors
    assert "syntax" in str(errors[0]).lower() or "loads" in str(errors[0]).lower()


def test_fixed_segment_is_the_longest_fixed_run(tmp_path):
    """The shortcut key is the longest fixed run; a line of only gaps has none."""
    assert fixed_segment("def *(*") == "def"
    assert fixed_segment("Search: *") == "Search:"
    assert fixed_segment("* *") is None


def test_every_file_is_asked_not_only_the_first_hundred(tmp_path):
    """Errors in the 5th, 150th and 349th of 350 files are all reported."""
    import subprocess
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    (root / ".lekalo14").mkdir()
    (root / ".lekalo14/project.yaml").write_text("format: 1\n")
    (root / ".lekalo14/patterns.yaml").write_text(
        'tool:\n  description: A tool module\n  files: "tools/{name}.py"\n  validators: flagged_names\n')
    (root / ".lekalo14/validators").mkdir()
    (root / ".lekalo14/validators/flagged_names.py").write_text(
        '"""Flag three names."""\nBAD = "flagged"\n'
        'FLAGGED = {"f004.py", "f149.py", "f348.py"}\n\n\n'
        'def flagged_names(file):\n    """A few files are flagged on purpose."""\n'
        '    if file.path.name in FLAGGED or "flagged" in file.anywhere:\n'
        '        return "flagged on purpose"\n    return True\n')
    (root / "tools").mkdir()
    for index in range(350):
        (root / f"tools/f{index:03d}.py").write_text("x = 1\n")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "base"], cwd=root, check=True)
    from lekalo14 import lekalo14_check
    errors = lekalo14_check(root)
    named = sorted(f.split(":")[0] for f in errors)
    assert named == ["tools/f004.py", "tools/f149.py", "tools/f348.py"], errors


def test_a_child_that_answers_fewer_files_is_an_error(tmp_path):
    """When the child answers fewer files than it was asked, the check says so."""
    from lekalo14.runner import ask_child

    class ShortChild:
        """A child that answers only one file per batch, in the real answer shape."""

        name = "short_check"

        def ask_many(self, items, files):
            """Answer the first item and forget the rest."""
            return [{"answer": True} for _ in items[:1]]

    asks = [("tools/x.py", "x = 1\n"), ("tools/y.py", "y = 1\n")]
    errors = ask_child("short_check", ShortChild(), asks, [])
    assert len(errors) == 1
    assert "asked 2" in errors[0].expected and "answered 1" in errors[0].expected


def test_bad_at_path_probes_share_one_batch():
    """All BAD-at-path probes of one child travel in one message."""
    from lekalo14.runner import _ask_work

    class Child:
        """A child that records the batches it is asked."""

        def __init__(self):
            """Start with no recorded batches."""
            self.calls = []

        def ask_many(self, items, files):
            """Record a batch and answer every item."""
            self.calls.append(list(items))
            return [{"answer": True} if not item.get("fresh") else {"answer": "bad"}
                    for item in items]

    paths = [f"tools/t{index}.py" for index in range(50)]
    asks = [(path, "x = 1\n") for path in paths]
    child = Child()
    normal, errors = _ask_work(
        "many_paths", child, [("key", asks, {})], [],
        [({}, [("tools/sample.py", "x = 2\n")])], paths)
    fresh_calls = [call for call in child.calls if any(item.get("fresh") for item in call)]
    assert len(fresh_calls) == 1, [len(call) for call in fresh_calls]
    assert len(fresh_calls[0]) == len(paths)
    assert errors == [] and len(normal) == 1


def test_shortcut_never_takes_the_file_apart_when_the_fixed_part_is_absent(tmp_path):
    """A missing fixed part is an answer: no take-apart error, no code error."""
    errors, _hit, stop = _judge(tmp_path, "tools/x.py", "# Title\n\nBody.\n",
                                "code", "def *(*")
    assert len(errors) == 1 and "add the line" in errors[0].fix and not stop, errors
    assert "a file with code" not in errors[0].expected
    errors, _hit, stop = _judge(tmp_path, "docs/page.md", "# Title\n\nBody.\n",
                                "code", "def *(*")
    assert len(errors) == 1 and "a file with code" in errors[0].expected, errors
    errors, _hit, stop = _judge(tmp_path, "tools/x.py", "def broken(:\n    pass\n",
                                "code", "ZZZ*", False)
    assert len(errors) == 1 and "add the line" in errors[0].fix, errors
    errors, _hit, stop = _judge(tmp_path, "tools/x.py", "def broken(:\n    pass\n",
                                "code", "TODO*", True)
    assert errors == [] and not stop


def _padded_project(tmp_path):
    """Sixty owned files, half without the required comment line, each several KB."""
    import subprocess
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    folder = root / ".lekalo14"
    folder.mkdir()
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(
        'tool:\n  description: A tool module\n  files: "tools/{name}.py"\n'
        '  comment:\n    contain: "Search: *"\n  code:\n    contain: "def *(*"\n')
    (root / "tools").mkdir()
    for index in range(60):
        header = '"""Search: tool\n"""\n' if index % 2 == 0 else ""
        padding = "# padding\n" * 600
        (root / f"tools/t{index:02d}.py").write_text(
            header + padding + "def work():\n    pass\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "base"], cwd=root, check=True)
    return root


def test_parallel_place_checks_match_the_serial_answer(tmp_path, monkeypatch):
    """The forked place workers give the same errors, hits and pending as one process."""
    import lekalo14.judge as judge
    from lekalo14.config import config_read
    from lekalo14.files import assign
    from lekalo14.view import Cache
    root = _padded_project(tmp_path)
    config, _errors = config_read(root)
    names = sorted((root / "tools").glob("t*.py"))
    infos, _errors = assign(root, [name.relative_to(root).as_posix() for name in names],
                            config, Cache())
    monkeypatch.setattr(judge, "_place_workers", lambda infos: 1)
    serial = judge._parallel_place_checks(root, infos, config, Cache())
    monkeypatch.undo()
    parallel = judge._parallel_place_checks(root, infos, config, Cache())
    assert sorted(str(error) for error in parallel[0]) == sorted(str(error) for error in serial[0])
    assert parallel[1] == serial[1]
    assert [info.path for info in parallel[2]] == [info.path for info in serial[2]]


def test_a_place_worker_that_fails_is_an_error_not_a_pass(tmp_path, monkeypatch):
    """A lost place worker is named, so the check does not pass silently."""
    import lekalo14.judge as judge
    from lekalo14.config import config_read
    from lekalo14.files import assign
    from lekalo14.view import Cache
    root = _padded_project(tmp_path)
    config, _errors = config_read(root)
    names = sorted((root / "tools").glob("t*.py"))
    infos, _errors = assign(root, [name.relative_to(root).as_posix() for name in names],
                            config, Cache())
    def boom(_root, _chunk, _config, _cache):
        raise RuntimeError("lost")
    monkeypatch.setattr(judge, "_place_chunk", boom)
    errors, _hits, _pending = judge._parallel_place_checks(root, infos, config, Cache())
    assert len(errors) == 1 and errors[0].name == "check" and "lost place answers" in errors[0].fix


def test_one_cache_per_child_for_the_whole_run(tmp_path):
    """A file opened after it was judged sees the text from the request, not the disk."""
    import subprocess
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    folder = root / ".lekalo14" / "validators"
    folder.mkdir(parents=True)
    (root / ".lekalo14" / "project.yaml").write_text("format: 1\n")
    (root / ".lekalo14" / "patterns.yaml").write_text(
        'tool:\n  description: A tool module\n  files: "tools/{name}.py"\n'
        "  validators: shared_view\n")
    (folder / "shared_view.py").write_text(
        '"""Shared view."""\nBAD = "nope"\n\n\n'
        "def shared_view(file):\n"
        '    """See whether the child kept the text it was given."""\n'
        '    if "MARKER" in file.open("tools/b.py").anywhere:\n'
        '        return "cached"\n'
        '    return "disk"\n')
    tools = root / "tools"
    tools.mkdir()
    (tools / "a.py").write_text("x = 1\n")
    (tools / "b.py").write_text("y = 2\n")
    from lekalo14.runner import ask_child
    from lekalo14.validation.proxy import ValidatorChild
    child = ValidatorChild(root, "shared_view", 60).start()
    try:
        errors = ask_child("shared_view", child,
                           [("tools/b.py", "MARKER\n"), ("tools/a.py", "x = 1\n")],
                           ["tools/a.py", "tools/b.py"])
    finally:
        child.close()
    assert {error.file for error in errors} == {"tools/a.py", "tools/b.py"}
    assert all("cached" in error.expected for error in errors)


def test_many_files_use_several_children_with_the_same_answers(tmp_path, monkeypatch):
    """One validator in several children answers the same errors, in the same order."""
    import subprocess
    from lekalo14 import lekalo14_check
    from lekalo14 import judge
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    (root / ".lekalo14/validators").mkdir(parents=True)
    (root / ".lekalo14/project.yaml").write_text("format: 1\n")
    (root / ".lekalo14/patterns.yaml").write_text(
        'tool:\n  description: A tool module\n  files: "tools/{name}.py"\n'
        '  validators: flagged_names\n')
    (root / ".lekalo14/validators/flagged_names.py").write_text(
        '"""Flag every third file."""\nBAD = "flagged"\n\n\n'
        'def flagged_names(file):\n    """Flag every third file."""\n'
        '    if "flagged" in file.anywhere or file.path.name in {f"f{i:03d}.py" for i in range(0, 45, 3)}:\n'
        '        return "flagged on purpose"\n    return True\n')
    (root / "tools").mkdir()
    for index in range(45):
        (root / f"tools/f{index:03d}.py").write_text("x = 1\n")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    monkeypatch.setattr(judge, "_validator_workers", lambda total: 1)
    one = lekalo14_check(root)
    monkeypatch.setattr(judge, "_validator_workers", lambda total: 3)
    several = lekalo14_check(root)
    assert len(one) == 15, one
    assert one == several


def test_validator_workers_needs_enough_asks_and_text(tmp_path):
    """Few asks or little text is one child; enough of both is several."""
    key = ("check_00", ())
    small = [(key, [("app/f.py", "x = 1\n")] * 39, {})]
    assert _validator_workers(small) == 1
    thin = [(key, [("app/f.py", "x = 1\n")] * 40, {})]
    assert _validator_workers(thin) == 1
    heavy = [(key, [("app/f.py", "x" * 6000 + "\n")] * 40, {})]
    assert _validator_workers(heavy) > 1


def test_a_validators_time_is_wall_time_not_the_sum_of_children(tmp_path, monkeypatch, capsys):
    """A validator's number never exceeds the whole run, however many children answered."""
    import re
    import subprocess
    import time
    import lekalo14.judge as judge
    from lekalo14.cli import main
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    folder = root / ".lekalo14"
    (folder / "validators").mkdir(parents=True)
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(
        'tool:\n  description: A tool module\n  files: "tools/{name}.py"\n'
        "  validators: slow_check\n")
    (folder / "validators/slow_check.py").write_text(
        '"""Slow validator."""\nimport time\n\nBAD = "flagged"\n\n\n'
        'def slow_check(file):\n'
        '    """Take a short while for every file."""\n'
        '    time.sleep(0.02)\n'
        '    if "flagged" in file.anywhere:\n'
        '        return "flagged on purpose"\n'
        '    return True\n')
    (root / "tools").mkdir()
    for index in range(60):
        (root / f"tools/t{index:02d}.py").write_text("x = 1\n" * 800, encoding="utf-8")
    monkeypatch.setattr(judge.os, "cpu_count", lambda: 4)
    started = time.perf_counter()
    code = main(["check", "--time", str(root)])
    elapsed = (time.perf_counter() - started) * 1000.0
    out = capsys.readouterr().out
    shown = [float(number) for number in
             re.findall(r"time: validator slow_check ([0-9.]+) ms", out)]
    assert code == 0 and shown
    assert max(shown) <= elapsed


def test_a_validator_that_does_not_load_asked_about_two_files_has_one_error(tmp_path):
    """A validator that does not load asked about two files reports only its load error."""
    import subprocess
    from lekalo14 import lekalo14_check
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    folder = root / ".lekalo14" / "validators"
    folder.mkdir(parents=True)
    (root / ".lekalo14" / "project.yaml").write_text("format: 1\n")
    (root / ".lekalo14" / "patterns.yaml").write_text(
        'rule:\n  description: Rule.\n  files: "*.ini"\n  validators: [bad_load]\n')
    (folder / "bad_load.py").write_text(
        '"""Bad load."""\nimport os\nBAD = "bad"\n\n\n'
        'def bad_load(file):\n    """Judge."""\n    return True\n')
    (root / "a.ini").write_text("a = 1\n")
    (root / "b.ini").write_text("b = 1\n")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "base"], cwd=root, check=True)
    errors = lekalo14_check(root)
    assert len(errors) == 1, errors
    assert "bad_load" in errors[0]
    assert "does not load" in errors[0] or "ImportError" in errors[0]
    assert "expected one answer for every file asked" not in errors[0]
