"""Colours: the same words, painted for a person; files keep their colours and data stays data."""
import os
import pty
import re
import subprocess
import sys

from lekalo14 import lekalo14_check
from lekalo14.cli import main
from lekalo14.colour import paint


RULE = '''settings:
  description: The settings of the app
  files: "settings.ini"
  text:
    not_contain: "*password*"
'''
WEAKER = RULE.split("  text:")[0]
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def test_painted_text_has_the_same_words_as_plain_output(tmp_path, monkeypatch, capsys):
    """Stripping the colour codes from a forced paint gives back the plain output byte for byte."""
    root = _project(tmp_path)
    plain = _output(capsys, monkeypatch, ["check", str(root)], force=False)
    painted = _output(capsys, monkeypatch, ["check", str(root)], force=True)
    assert ANSI.sub("", painted) == plain
    (root / ".lekalo14/patterns.yaml").write_text(WEAKER)
    plain = _output(capsys, monkeypatch,
                    ["check", "--base", "HEAD", "--deploy", "./deploy.sh", str(root)], force=False)
    painted = _output(capsys, monkeypatch,
                      ["check", "--base", "HEAD", "--deploy", "./deploy.sh", str(root)], force=True)
    assert ANSI.sub("", painted) == plain


def test_project_files_are_violet_and_rule_files_are_blue(tmp_path, monkeypatch, capsys):
    """Every command paints project files violet and .lekalo14 files blue."""
    root = _project(tmp_path)
    out = _output(capsys, monkeypatch,
                  ["check", "--base", "HEAD", "--deploy", "./deploy.sh", str(root)], force=True)
    assert "\x1b[38;5;141msettings.ini" in out
    assert "\x1b[94m.lekalo14/patterns.yaml" in out
    monkeypatch.chdir(root)
    out = _output(capsys, monkeypatch, ["map", "settings.ini"], force=True)
    assert "\x1b[38;5;141msettings.ini" in out
    out = _output(capsys, monkeypatch, ["map", ".lekalo14/patterns.yaml"], force=True)
    assert "\x1b[94m.lekalo14/patterns.yaml" in out
    fresh = _fresh(tmp_path / "fresh")
    out = _output(capsys, monkeypatch, ["init", str(fresh)], force=True)
    assert "\x1b[94m.lekalo14/patterns.yaml" in out
    assert "\x1b[94m.lekalo14/project.yaml" in out


def test_a_tree_has_blue_names_and_violet_paths():
    """A design pattern, one inside it and a choice; a plain sentence stays plain."""
    tree = ("shop: The shop\n  cart+: One cart\n    rules?    a/{b}/rules.py or a/rules.py\n"
            "    or notes  a/notes.md\nhint: a word\nnext: do it")
    shown = paint(tree)
    assert ANSI.sub("", shown) == tree
    assert re.findall(r"\x1b\[94m(\w+)", shown) == ["shop", "cart", "rules", "notes"]
    assert re.findall(r"\x1b\[38;5;141m([^\x1b]+)", shown) == ["a/{b}/rules.py", "a/rules.py", "a/notes.md"]


def test_a_terminal_paints_but_a_pipe_does_not(tmp_path):
    """A real terminal gets colours; a pipe gets the same words without them."""
    root = _project(tmp_path)
    terminal = _subprocess_output(root, terminal=True)
    pipe = _subprocess_output(root, terminal=False)
    assert "\x1b[" in terminal
    assert "\x1b[" not in pipe
    equal = [re.sub(r"\d+\.\d s", "0.0 s", text) for text in (ANSI.sub("", terminal), pipe)]
    assert equal[0] == equal[1]


def test_no_color_and_dumb_terminal_stop_paint_while_force_color_paints_a_pipe(tmp_path):
    """NO_COLOR wins, TERM=dumb has no colours, and FORCE_COLOR paints even a pipe."""
    root = _project(tmp_path)
    assert "\x1b[" not in _subprocess_output(root, terminal=True, extra={"NO_COLOR": "1"})
    assert "\x1b[" not in _subprocess_output(root, terminal=True, extra={"TERM": "dumb"})
    assert "\x1b[" not in _subprocess_output(
        root, terminal=False, extra={"NO_COLOR": "1", "FORCE_COLOR": "1"})
    assert "\x1b[" in _subprocess_output(root, terminal=False, extra={"FORCE_COLOR": "1"})


def test_lekalo14_check_and_captured_output_never_paint(tmp_path, monkeypatch, capsys):
    """The function for tests and captured pytest output stay plain, even with FORCE_COLOR."""
    root = _project(tmp_path)
    monkeypatch.setenv("FORCE_COLOR", "1")
    errors = lekalo14_check(root)
    assert all("\x1b" not in error for error in errors)
    monkeypatch.delenv("FORCE_COLOR", raising=False)
    monkeypatch.delenv("NO_COLOR", raising=False)
    main(["check", str(root)])
    assert "\x1b" not in capsys.readouterr().out


def test_control_codes_in_names_do_not_paint_or_fake_a_line(tmp_path, monkeypatch, capsys):
    """A file or pattern with control codes is printed as one escaped line, never as colour or a fake line."""
    root = _project(tmp_path)
    evil = "evil\x1b[2J\nLOST     fake.py"
    (root / evil).write_text("x = 1\n")
    patterns = root / ".lekalo14/patterns.yaml"
    patterns.write_text(
        'settings:\n'
        '  description: "desc\\nLOST     fake\\x1b[2J"\n'
        '  files: "**/*.py"\n'
        '  comment:\n'
        '    contain: "Search: *"\n')
    out = _output(capsys, monkeypatch, ["check", str(root)], force=False)
    assert "\x1b" not in out
    assert "evil\\x1b[2J\\x0aLOST     fake.py" in out
    assert "\nLOST     fake.py" not in out
    monkeypatch.chdir(root)
    out = _output(capsys, monkeypatch, ["map", evil], force=False)
    assert "\x1b" not in out
    assert out.splitlines()[0].startswith("evil\\x1b[2J\\x0aLOST     fake.py")
    assert "desc LOST fake\\x1b[2J" in out
    out = _output(capsys, monkeypatch, ["map", evil], force=True)
    assert "\x1b[2J" not in out
    existing = _fresh(tmp_path / "existing")
    (existing / ".lekalo14").mkdir()
    (existing / ".lekalo14/project.yaml").write_text("format: 1\n")
    (existing / ".lekalo14/patterns.yaml").write_text(
        'tool:\n  description: Tools.\n  files: "tools/*.py"\n')
    (existing / evil).write_text("x = 1\n")
    _git(existing, "add", "-A")
    _git(existing, "commit", "-qm", "evil")
    out = _output(capsys, monkeypatch, ["init", str(existing)], force=False)
    assert "\x1b" not in out
    assert "no pattern for evil\\x1b[2J\\x0aLOST     fake.py" in out
    assert "\nLOST     fake.py" not in out


def test_bidi_and_non_utf8_names_are_escaped_and_letters_stay(tmp_path):
    """Bidi marks, separators and non-UTF8 names are escaped; letters of every language stay."""
    from lekalo14.colour import _one_line
    assert _one_line("Привет 日本語 \u202e\u2066\u2028") == "Привет 日本語 \\x202e\\x2066\\x2028"
    assert _one_line("\udcff") == "\\xdcff"
    root = tmp_path / "proj"
    (root / ".lekalo14").mkdir(parents=True)
    (root / ".lekalo14/project.yaml").write_text("format: 1\n")
    (root / ".lekalo14/patterns.yaml").write_text(
        'rule:\n  description: Rule.\n  files: "*.txt"\n  comment:\n    contain: "Search: *"\n')
    name = os.fsencode(root) + b"/bad\xff.txt"
    with open(name, "wb") as handle:
        handle.write(b"x = 1\n")
    _git(root, "init", "-q", "-b", "master")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "first")
    errors = lekalo14_check(root)
    text = "\n".join(errors)
    assert "bad\\xdcff.txt" in text
    assert all(not (0xD800 <= ord(char) <= 0xDFFF) for char in text)


def _git(root, *args):
    """Run git in one throwaway project."""
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
                   cwd=root, check=True, capture_output=True)


def _project(tmp_path):
    """A committed project with one rule and one file that breaks it."""
    root = tmp_path / "server"
    (root / ".lekalo14").mkdir(parents=True)
    (root / ".lekalo14/project.yaml").write_text("format: 1\n")
    (root / ".lekalo14/patterns.yaml").write_text(RULE)
    (root / "settings.ini").write_text("currency = EUR\npassword = 123\n")
    _git(root, "init", "-q", "-b", "master")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "first")
    return root


def _fresh(root):
    """An empty git project ready for init."""
    root.mkdir()
    _git(root, "init", "-q", "-b", "master")
    (root / "app.py").write_text('"""App."""\n')
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "first")
    return root


def _capture(capsys, argv):
    """Run main and return what it printed, with the time made stable."""
    main(argv)
    return re.sub(r"\d+\.\d s", "0.0 s", capsys.readouterr().out)


def _output(capsys, monkeypatch, argv, force):
    """Run main once with forced colour or with the plain environment."""
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("FORCE_COLOR", raising=False)
    monkeypatch.delenv("TERM", raising=False)
    if force:
        monkeypatch.setenv("FORCE_COLOR", "1")
    return _capture(capsys, argv)


def _subprocess_output(root, terminal, extra=None):
    """Run check in a child: on a pseudo-terminal or through a pipe."""
    env = {key: value for key, value in os.environ.items()
           if key not in ("NO_COLOR", "FORCE_COLOR", "TERM")}
    env["PYTHONPATH"] = os.getcwd()
    env["TERM"] = "xterm-256color"
    env.update(extra or {})
    argv = [sys.executable, "-c",
            "import sys; from lekalo14.cli import main; raise SystemExit(main(sys.argv[1:]))",
            "check", str(root)]
    if not terminal:
        run = subprocess.run(argv, cwd=root, env=env, capture_output=True)
        return run.stdout.decode("utf-8")
    master, slave = pty.openpty()
    process = subprocess.Popen(argv, cwd=root, env=env, stdin=subprocess.DEVNULL,
                               stdout=slave, stderr=slave, close_fds=True)
    os.close(slave)
    chunks = []
    while True:
        try:
            chunk = os.read(master, 4096)
        except OSError:
            break
        if not chunk:
            break
        chunks.append(chunk)
    os.close(master)
    process.wait(timeout=30)
    return b"".join(chunks).decode("utf-8", "replace").replace("\r\n", "\n")
