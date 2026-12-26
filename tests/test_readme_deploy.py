"""The README and the guide show what a stopped deploy prints: the very words of the program."""
import contextlib
import html
import io
import re
import subprocess
from pathlib import Path

from draw_terminal import SIZES, THEMES, draw_name, draw_terminal
from lekalo14.cli import main
from lekalo14.colour import paint

RULE = '''settings:
  description: The settings of the app
  files: "settings.ini"
  text:
    not_contain: "*password*"
'''
WEAKER = RULE.split("  text:")[0]


def _git(root, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
                   cwd=root, check=True, capture_output=True)


def _project(tmp_path):
    """The project of the README: one file, one rule, one deploy behind it."""
    root = tmp_path / "server"
    (root / ".lekalo14").mkdir(parents=True)
    (root / ".lekalo14/project.yaml").write_text("format: 1\n")
    (root / ".lekalo14/patterns.yaml").write_text(RULE)
    (root / "settings.ini").write_text("currency = EUR\n")
    _git(root, "init", "-q", "-b", "master")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "first")
    _git(root, "tag", "deployed")
    (root / "settings.ini").write_text("currency = EUR\npassword = 12345\n")
    return root


def _equal(text):
    """The time and the code differ in each project, so they are made equal."""
    text = re.sub(r"\d+\.\d s", "0.0 s", text)
    return re.sub(r"LEKALO14_CONSENT=[0-9a-f]{12}", "LEKALO14_CONSENT=CODE", text)


def _shown(output):
    """The output as the README holds it: no time and no closing notes."""
    output = _equal(output)
    return output.split("\n\nnote ")[0].strip("\n")


def _readme():
    """The text of the README and the guide, its times and codes made equal."""
    root = Path(__file__).resolve().parents[1]
    text = "\n".join((root / name).read_text(encoding="utf-8") for name in ("README.md", "docs/guide.md"))
    return _equal(text)


def _deploy(root, monkeypatch, capsys):
    """One start of the deploy command: its exit code and what it printed."""
    monkeypatch.delenv("FORCE_COLOR", raising=False)
    monkeypatch.delenv("LEKALO14_CONSENT", raising=False)
    code = main(["check", "--base", "deployed", "--deploy", "./deploy.sh", str(root)])
    return code, _shown(capsys.readouterr().out)


def test_readme_shows_a_file_that_breaks_a_rule(tmp_path, monkeypatch, capsys):
    """The first example is the output of a deploy with a wrong file."""
    code, output = _deploy(_project(tmp_path), monkeypatch, capsys)
    assert code == 1
    assert output in _readme(), output


def test_readme_shows_a_deleted_rule(tmp_path, monkeypatch, capsys):
    """The second example is the output of a deploy that lost the rule."""
    root = _project(tmp_path)
    (root / ".lekalo14/patterns.yaml").write_text(WEAKER)
    code, output = _deploy(root, monkeypatch, capsys)
    assert code == 1
    assert output in _readme(), output


LABELS = {"file": "A stopped deploy: settings.ini breaks a rule; the output names the line and shows the rule.",
          "rule": "A stopped deploy: a rule was deleted; the output shows two ways, "
                  "the rule before and after, and the command that accepts the change."}


def pictures(folder):
    """Every picture of a stopped deploy, drawn from what the program prints now."""
    drawn = {}
    for case, label in LABELS.items():
        root = _project(folder / case)
        if case == "rule":
            (root / ".lekalo14/patterns.yaml").write_text(WEAKER)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            main(["check", "--base", "deployed", "--deploy", "./deploy.sh", str(root)])
        text = paint(_shown(out.getvalue()).replace("CODE", "7f3a91c2b04d"))
        for theme in THEMES:
            for size in SIZES:
                drawn[f"stopped-{case}{size}-{theme}.svg"] = draw_terminal(text, theme, size, label)
    root = Path(__file__).resolve().parents[1]
    pages = [root / "README.md", *sorted((root / "docs").glob("*.md"))]
    text = "\n".join(page.read_text(encoding="utf-8") for page in pages)
    for name in re.findall(r'/file-[^"]+" width="\d+" align="absmiddle" alt="([^"]+)"', text):
        picture, _width, svg = draw_name(html.unescape(name))
        drawn[picture] = svg
    return drawn


def test_pictures_of_the_terminal_are_what_the_program_prints(tmp_path, monkeypatch):
    """A changed output needs new pictures: python tests/draw_terminal.py."""
    monkeypatch.delenv("FORCE_COLOR", raising=False)
    monkeypatch.delenv("LEKALO14_CONSENT", raising=False)
    folder = Path(__file__).resolve().parents[1] / "docs/img"
    drawn = pictures(tmp_path)
    assert {path.name for path in folder.glob("file-*.svg")} == {name for name in drawn if name[:5] == "file-"}
    for name, picture in drawn.items():
        assert (folder / name).read_text(encoding="utf-8") == picture, name
