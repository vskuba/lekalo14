"""Holes found by reading the whole engine: each test fails without its repair."""
import re
import subprocess

from lekalo14 import isolation
from lekalo14.cli import main
from lekalo14.report import check_outcome

VALIDATOR = '''"""Opens another file."""
BAD = "bad"


def open_other(file):
    """Every file reads another one."""
    if "bad" in file.anywhere:
        return "bad"
    file.open("app/a1.py")
    return True
'''


def _project(root, files):
    """A git project with one commit."""
    for rel, text in {".lekalo14/project.yaml": "format: 1\n", **files}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
    for args in (["init", "-q"], ["add", "-A"],
                 ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "1"]):
        subprocess.run(["git", *args], cwd=root, check=True)
    return root


def test_a_broken_line_named_permission_stays_when_a_loss_is_permitted(tmp_path, monkeypatch, capsys):
    """The code permits the lost rule and not a file that breaks another rule."""
    rules = 'tool:\n  description: A tool\n  files: "app/{name}.py"\n  anywhere:\n    contain:\n'
    root = _project(tmp_path, {
        ".lekalo14/patterns.yaml": rules + '      - "permission"\n      - "ratchet"\n      - "# *"\n',
        "app/a.py": "# a\npermission\nratchet\n"})
    (root / ".lekalo14/patterns.yaml").write_text(rules + '      - "permission"\n      - "ratchet"\n')
    (root / "app/a.py").write_text("# a\n")
    monkeypatch.delenv("LEKALO14_CONSENT", raising=False)
    assert main(["check", str(root), "--base", "HEAD"]) == 1
    code = re.search(r"LEKALO14_CONSENT=([0-9a-f]{12})", capsys.readouterr().out)[1]
    monkeypatch.setenv("LEKALO14_CONSENT", code)
    assert main(["check", str(root), "--base", "HEAD"]) == 1
    out = capsys.readouterr().out
    assert "2 errors in 1 file" in out and "permission" in out and "ratchet" in out


def test_ignored_files_do_not_break_a_validator_of_many_files(tmp_path):
    """From 16 files on the texts are sent ahead, without the ignored ones."""
    root = _project(tmp_path, {
        ".lekalo14/project.yaml": 'format: 1\nignore:\n  - files: "gen/**"\n    description: Made\n',
        ".lekalo14/patterns.yaml": ('tool:\n  description: A tool\n  files: "app/{name}.py"\n'
                                    '  validators:\n    - open_other\n'),
        ".lekalo14/validators/open_other.py": VALIDATOR,
        "gen/x.py": "x = 1\n", **{f"app/a{number}.py": "x = 1\n" for number in range(20)}})
    assert check_outcome(root).errors == []


def test_a_deploy_without_isolation_stops_for_a_validator_in_a_subfolder(tmp_path, monkeypatch):
    """No code of the project runs at a deploy when the machine cannot lock it in."""
    root = _project(tmp_path, {
        ".lekalo14/patterns.yaml": 'tool:\n  description: A tool\n  files: "app/{name}.py"\n',
        ".lekalo14/validators/sub/open_other.py": VALIDATOR, "app/a1.py": "x = 1\n"})
    ran = tmp_path / "ran"
    (root / ".lekalo14/validators/sub/open_other.py").write_text(
        VALIDATOR + f"\nopen({str(ran)!r}, 'w').write('x')\n")
    monkeypatch.setattr(isolation, "isolation_works", lambda *args, **kwargs: (False, "switched off"))
    outcome = check_outcome(root, base="HEAD")
    assert "validators need isolation" in str(outcome.errors[0])
    assert not ran.exists()


def test_a_file_of_two_patterns_says_what_to_add_too(tmp_path, capsys):
    """The words are the same whether one pattern or two look at the file."""
    root = _project(tmp_path, {
        ".lekalo14/patterns.yaml": (
            'tool:\n  description: A tool\n  files: "app/{name}.py"\n  comment:\n    contain: "Search: *"\n'
            'short:\n  description: Short\n  files: "app/*"\n  text:\n    not_contain: "secret*"\n'),
        "app/a.py": "x = 'secret one'\n"})
    assert main(["check", str(root), "--base", "HEAD"]) == 1
    out = capsys.readouterr().out
    assert "app/a.py  add a line to a comment, for example: Search: ... (pattern tool)" in out
    assert 'app/a.py:1  remove this line: "secret*" is forbidden (pattern short)' in out
    assert "The rule, .lekalo14/patterns.yaml:" in out
