"""One golden text for every shape of the lock output, whole and byte for byte."""
import re
import subprocess

from lekalo14 import ratchet
from lekalo14.cli import main
from lekalo14.commands.check_report import _to_fix
from lekalo14.ratchet import ratchet_result
from lekalo14.report import check_outcome

RULE = '''settings:
  description: The settings of the app
  files: "settings.ini"
  text:
    not_contain: "*password*"
'''
WEAKER = RULE.split("  text:")[0]
DELETED = '''tool:
  description: Tools.
  files: "app/*.py"
  comment:
    contain: "Search: *"
'''

GOLDEN_CHANGED_RULE = """\
STOPPED  the deploy will not pass: the rules were changed, 1 rule is lost
files    3 files, 1 pattern, 0 validators, 0.0 s: OK

LOST     settings.ini: "*password*" is no longer forbidden in its text (pattern settings)

         ATTENTION! This deploy changes the rules in the code of the project. There are two ways:

         1. Keep the rule. Put the lines marked + back into .lekalo14/patterns.yaml:

              settings:
                description: The settings of the app
                files: "settings.ini"
            +   text:
            +     not_contain: "*password*"

         2. Change the rules for good: a person runs the command below on the server.
            It accepts the new rules and lets the next start of the deploy pass:

            BEFORE, .lekalo14/patterns.yaml:
              settings:
                description: The settings of the app
                files: "settings.ini"
            -   text:
            -     not_contain: "*password*"

            AFTER, .lekalo14/patterns.yaml:
              settings:
                description: The settings of the app
                files: "settings.ini"

            The command that accepts these changes:

            export LEKALO14_CONSENT=<CODE>

            From then on the rules are as in AFTER, and nobody will be asked about it again.
            The code fits only this change; any later change of .lekalo14/ needs a new one.

note     no pattern watches the file that starts lekalo14; an example stands at the end of .lekalo14/patterns.yaml
"""

GOLDEN_DELETED_FILE = """\
STOPPED  the deploy will not pass: 1 rule is lost
files    2 files, 0 patterns, 0 validators, 0.0 s: OK

LOST     app/send.py is deleted: "Search: *" is no longer checked

         ATTENTION! This deploy loses a check for good. There are two ways:

         1. Keep the check: put back the file that was deleted or moved.
         2. Agree to lose it: a person runs this command on the server.
            It accepts the loss and lets the next start of the deploy pass:

            export LEKALO14_CONSENT=<CODE>

            From then on nobody will be asked about it again.
            The code fits only this change; any later change of .lekalo14/ needs a new one.

note     no pattern watches the file that starts lekalo14; an example stands at the end of .lekalo14/patterns.yaml
"""

GOLDEN_UNREADABLE_BASE = """\
STOPPED  the deploy will not pass: the earlier description cannot be read
files    3 files, 1 pattern, 0 validators, 0.0 s: OK

LOST     the earlier description at <BASE> cannot be read: a readable description on <BASE> (.lekalo14/patterns.yaml:1: at least one pattern)

         ATTENTION! This deploy loses a check for good. There are two ways:

         1. Fix the earlier description on the base branch.
         2. Agree to lose it: a person runs this command on the server.
            It accepts the loss and lets the next start of the deploy pass:

            export LEKALO14_CONSENT=<CODE>

            From then on nobody will be asked about it again.
            The code fits only this change; any later change of .lekalo14/ needs a new one.

note     no pattern watches the file that starts lekalo14; an example stands at the end of .lekalo14/patterns.yaml
"""

GOLDEN_WRONG_CODE = """\
STOPPED  the deploy will not pass: the rules were changed, 1 rule is lost
files    3 files, 1 pattern, 0 validators, 0.0 s: OK

LOST     settings.ini: "*password*" is no longer forbidden in its text (pattern settings)

         You gave <GIVEN>; this change needs <CODE>.

         ATTENTION! This deploy changes the rules in the code of the project. There are two ways:

         1. Keep the rule. Put the lines marked + back into .lekalo14/patterns.yaml:

              settings:
                description: The settings of the app
                files: "settings.ini"
            +   text:
            +     not_contain: "*password*"

         2. Change the rules for good: a person runs the command below on the server.
            It accepts the new rules and lets the next start of the deploy pass:

            BEFORE, .lekalo14/patterns.yaml:
              settings:
                description: The settings of the app
                files: "settings.ini"
            -   text:
            -     not_contain: "*password*"

            AFTER, .lekalo14/patterns.yaml:
              settings:
                description: The settings of the app
                files: "settings.ini"

            The command that accepts these changes:

            export LEKALO14_CONSENT=<CODE>

            From then on the rules are as in AFTER, and nobody will be asked about it again.
            The code fits only this change; any later change of .lekalo14/ needs a new one.

note     no pattern watches the file that starts lekalo14; an example stands at the end of .lekalo14/patterns.yaml
"""

GOLDEN_PERMITTED = """\
OK      3 files, 1 pattern, 0 validators, 0.0 s
lock    3 rules, 0 lost, 1 permitted, 0 added since the last deploy (<BASE>)

permitted  settings.ini: "*password*" is no longer forbidden in its text (pattern settings)
           with the permission code <CODE>

note    no pattern watches the file that starts lekalo14; an example stands at the end of .lekalo14/patterns.yaml
"""

GOLDEN_WARNING = """\
WARNING  the deploy will not pass: 1 rule is lost
files    2 files, 0 patterns, 0 validators, 0.0 s: OK

LOST     app/send.py is deleted: "Search: *" is no longer checked

         ATTENTION! This deploy loses a check for good. There are two ways:

         1. Keep the check: put back the file that was deleted or moved.
         2. Agree to lose it: a person runs this command on the server.
            It accepts the loss and lets the next start of the deploy pass:

            export LEKALO14_CONSENT=<CODE>

            From then on nobody will be asked about it again.
            The code fits only this change; any later change of .lekalo14/ needs a new one.

         This check compared with <BASE>; the deploy decides by its own base.
"""

GOLDEN_LOST_WITH_FILE_FAULT = """\
STOPPED  the deploy will not pass: the rules were changed, 1 rule is lost
files    3 files, 1 pattern, 0 validators, 0.0 s: OK

LOST     settings.ini: "*password*" is no longer forbidden in its text (pattern settings)

         ATTENTION! This deploy changes the rules in the code of the project. There are two ways:

         1. Keep the rule. Put the lines marked + back into .lekalo14/patterns.yaml:

              settings:
                description: The settings of the app
                files: "settings.ini"
            +   text:
            +     not_contain: "*password*"

            Then fix the file:

            settings.ini:2  remove this line: "*password*" is forbidden (pattern settings)

         2. Change the rules for good: a person runs the command below on the server.
            It accepts the new rules and lets the next start of the deploy pass:

            BEFORE, .lekalo14/patterns.yaml:
              settings:
                description: The settings of the app
                files: "settings.ini"
            -   text:
            -     not_contain: "*password*"

            AFTER, .lekalo14/patterns.yaml:
              settings:
                description: The settings of the app
                files: "settings.ini"

            The command that accepts these changes:

            export LEKALO14_CONSENT=<CODE>

            From then on the rules are as in AFTER, and nobody will be asked about it again.
            The code fits only this change; any later change of .lekalo14/ needs a new one.

note     no pattern watches the file that starts lekalo14; an example stands at the end of .lekalo14/patterns.yaml
"""

GOLDEN_NO_LOSS_WITH_NOTES = """\
OK      3 files, 1 pattern, 0 validators, 0.0 s
lock    4 rules, 0 lost, 0 added since the last deploy (<BASE>)

note    no pattern watches the file that starts lekalo14; an example stands at the end of .lekalo14/patterns.yaml
note    new pattern extra: 0 files, demands nothing
"""

GOLDEN_FILE_FAULT = """\
STOPPED  the deploy will not pass: 1 error in 1 file
files    3 files, 1 pattern, 0 validators, 0.0 s

         Fix the file:

         settings.ini:2  remove this line: "*password*" is forbidden (pattern settings)

         The rule, .lekalo14/patterns.yaml:
           settings:
             description: The settings of the app
             files: "settings.ini"
             text:
               not_contain: "*password*"

note     no pattern watches the file that starts lekalo14; an example stands at the end of .lekalo14/patterns.yaml
"""

GOLDEN_FILE_FAULT_WITH_CODE = """\
STOPPED  the deploy will not pass: 1 error in 1 file
files    3 files, 1 pattern, 0 validators, 0.0 s

         Fix the file:

         settings.ini:2  remove this line: "*password*" is forbidden (pattern settings)

         The rule, .lekalo14/patterns.yaml:
           settings:
             description: The settings of the app
             files: "settings.ini"
             text:
               not_contain: "*password*"

         The code <GIVEN> does not help here: a code is for the rules, a file has to fit them.

note     no pattern watches the file that starts lekalo14; an example stands at the end of .lekalo14/patterns.yaml
"""

GOLDEN_PHASE_ONE = """\
ERRORS  1 in .lekalo14/; the files were not checked

.lekalo14/patterns.yaml:1  patterns: expected at least one pattern. Fix: add patterns.yaml or patterns/<topic>.yaml
"""

GOLDEN_PHASE_ONE_BASE = """\
STOPPED  the deploy will not pass: 1 in .lekalo14/; the files were not checked

.lekalo14/patterns.yaml:1  patterns: expected at least one pattern. Fix: add patterns.yaml or patterns/<topic>.yaml
"""

GOLDEN_NO_BASE_FILE = """\
ERRORS  1 in 1 file; 3 files, 1 pattern, 0 validators, 0.0 s
lock    4 rules, 0 lost, 0 added since <BASE>

settings.ini:2  *password*: remove the line
"""


def test_golden_changed_rule_is_whole_output(tmp_path, monkeypatch, capsys):
    """A stopped deploy with a changed rule is one whole golden text."""
    root, base = _project(tmp_path, "changed", RULE, {"settings.ini": "currency = EUR\n"})
    (root / ".lekalo14/patterns.yaml").write_text(WEAKER)
    code = ratchet_result(root, base).code
    got = _check(root, monkeypatch, capsys, "--base", base)
    assert got == _filled(GOLDEN_CHANGED_RULE, BASE=base[:12], CODE=code)


def test_golden_deleted_file_is_whole_output(tmp_path, monkeypatch, capsys):
    """A stopped deploy by a deleted file is one whole golden text."""
    root, base = _project(tmp_path, "deleted", DELETED,
                          {"app/send.py": '"""Search: x\n"""\n'})
    (root / "app/send.py").unlink()
    code = ratchet_result(root, base).code
    got = _check(root, monkeypatch, capsys, "--base", base)
    assert got == _filled(GOLDEN_DELETED_FILE, CODE=code)


def test_golden_unreadable_base_is_whole_output(tmp_path, monkeypatch, capsys):
    """An unreadable base is one whole golden text."""
    root, _base = _project(tmp_path, "unreadable", RULE,
                           {"settings.ini": "currency = EUR\n"})
    (root / ".lekalo14/patterns.yaml").unlink()
    base = _commit(root, "broken")
    (root / ".lekalo14/patterns.yaml").write_text(RULE)
    code = ratchet_result(root, base).code
    got = _check(root, monkeypatch, capsys, "--base", base)
    assert got == _filled(GOLDEN_UNREADABLE_BASE, BASE=base[:12], CODE=code)


def test_golden_wrong_code_is_whole_output(tmp_path, monkeypatch, capsys):
    """A wrong permission code is one whole golden text."""
    root, base = _project(tmp_path, "wrong", RULE,
                          {"settings.ini": "currency = EUR\n"})
    (root / ".lekalo14/patterns.yaml").write_text(WEAKER)
    code = ratchet_result(root, base).code
    given = "000000000000" if code != "000000000000" else "111111111111"
    got = _check(root, monkeypatch, capsys, "--base", base,
                 env={"LEKALO14_CONSENT": given})
    assert got == _filled(GOLDEN_WRONG_CODE, BASE=base[:12], CODE=code, GIVEN=given)


def test_golden_permitted_is_whole_output(tmp_path, monkeypatch, capsys):
    """A permitted loss is one whole golden text."""
    root, base = _project(tmp_path, "permitted", RULE,
                          {"settings.ini": "currency = EUR\n"})
    (root / ".lekalo14/patterns.yaml").write_text(WEAKER)
    code = ratchet_result(root, base).code
    got = _check(root, monkeypatch, capsys, "--base", base,
                 env={"LEKALO14_CONSENT": code})
    assert got == _filled(GOLDEN_PERMITTED, BASE=base[:12], CODE=code)


def test_golden_warning_without_base_is_whole_output(tmp_path, monkeypatch, capsys):
    """A warning without base is one whole golden text."""
    root, base = _project(tmp_path, "warning", DELETED,
                          {"app/send.py": '"""Search: x\n"""\n'})
    (root / "app/send.py").unlink()
    code = ratchet_result(root, base).code
    got = _check(root, monkeypatch, capsys)
    assert got == _filled(GOLDEN_WARNING, BASE=base[:12], CODE=code)


def test_golden_lost_rule_with_file_error_is_whole_output(tmp_path, monkeypatch, capsys):
    """A lost rule together with a file error is one whole golden text."""
    root, base = _project(tmp_path, "lostfile", RULE,
                          {"settings.ini": "currency = EUR\n"})
    (root / ".lekalo14/patterns.yaml").write_text(WEAKER)
    (root / "settings.ini").write_text("currency = EUR\npassword = 1\n")
    code = ratchet_result(root, base).code
    got = _check(root, monkeypatch, capsys, "--base", base)
    assert got == _filled(GOLDEN_LOST_WITH_FILE_FAULT, BASE=base[:12], CODE=code)


def test_golden_no_loss_with_notes_is_whole_output(tmp_path, monkeypatch, capsys):
    """A clean check with notes is one whole golden text."""
    root, base = _project(tmp_path, "notes", DELETED,
                          {"app/send.py": '"""Search: x\n"""\n'})
    (root / ".lekalo14/patterns.yaml").write_text(
        DELETED + 'extra:\n  description: Extra.\n  files: "extra/**"\n')
    got = _check(root, monkeypatch, capsys, "--base", base)
    assert got == _filled(GOLDEN_NO_LOSS_WITH_NOTES, BASE=base[:12])


def test_golden_file_error_with_base_is_whole_output(tmp_path, monkeypatch, capsys):
    """A file error with base names the rule and the file in one whole golden text."""
    root, base = _project(tmp_path, "fileerror", RULE,
                          {"settings.ini": "currency = EUR\n"})
    (root / "settings.ini").write_text("currency = EUR\npassword = 12345\n")
    got = _check(root, monkeypatch, capsys, "--base", base)
    assert got == GOLDEN_FILE_FAULT
    outcome = check_outcome(root, base=base)
    error = next(item for item in outcome.errors if item.file == "settings.ini")
    assert ratchet.repair(error, outcome.config) == (
        'settings.ini:2  remove this line: "*password*" is forbidden (pattern settings)')
    fix = "\n".join(_to_fix(outcome.errors, outcome.config, None, False))
    assert "         Fix the file:" in fix
    assert ("         The rule, .lekalo14/patterns.yaml:\n"
            "           settings:\n"
            "             description: The settings of the app\n"
            '             files: "settings.ini"\n'
            "             text:\n"
            '               not_contain: "*password*"') in fix


def test_golden_file_error_with_code_is_whole_output(tmp_path, monkeypatch, capsys):
    """A file error with a permission code says the code does not help, whole and exact."""
    root, base = _project(tmp_path, "filecode", RULE,
                          {"settings.ini": "currency = EUR\n"})
    (root / "settings.ini").write_text("currency = EUR\npassword = 1\n")
    got = _check(root, monkeypatch, capsys, "--base", base,
                 env={"LEKALO14_CONSENT": "abcdefabcdef"})
    assert got == _filled(GOLDEN_FILE_FAULT_WITH_CODE, GIVEN="abcdefabcdef")


def test_golden_phase_one_errors_with_and_without_base(tmp_path, monkeypatch, capsys):
    """A phase-one error prints ERRORS without base and STOPPED with base."""
    root, base = _project(tmp_path, "phase", RULE,
                          {"settings.ini": "currency = EUR\n"})
    (root / ".lekalo14/patterns.yaml").unlink()
    assert _check(root, monkeypatch, capsys) == GOLDEN_PHASE_ONE
    assert _check(root, monkeypatch, capsys, "--base", base) == GOLDEN_PHASE_ONE_BASE


def test_golden_file_error_without_base_is_as_before(tmp_path, monkeypatch, capsys):
    """Without base a file error keeps the earlier ERRORS form, whole and exact."""
    root, base = _project(tmp_path, "nobase", RULE,
                          {"settings.ini": "currency = EUR\n"})
    (root / "settings.ini").write_text("currency = EUR\npassword = 1\n")
    got = _check(root, monkeypatch, capsys)
    assert got == _filled(GOLDEN_NO_BASE_FILE, BASE=base[:12])


def _git(root, *args):
    """Run git in a throwaway project."""
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
                   cwd=root, check=True, capture_output=True)


def _project(tmp_path, name, patterns, files):
    """A committed project with one base commit; return its root and hash."""
    root = tmp_path / name
    (root / ".lekalo14").mkdir(parents=True)
    (root / ".lekalo14/project.yaml").write_text("format: 1\n")
    (root / ".lekalo14/patterns.yaml").write_text(patterns)
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    _git(root, "init", "-q", "-b", "master")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "base")
    return root, _head(root)


def _commit(root, message):
    """Commit everything and return the full hash."""
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", message)
    return _head(root)


def _head(root):
    """The full hash of HEAD."""
    run = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, check=True,
                         capture_output=True, text=True)
    return run.stdout.strip()


def _check(root, monkeypatch, capsys, *args, env=None):
    """Run one check, return its whole output with time and root made stable."""
    monkeypatch.delenv("FORCE_COLOR", raising=False)
    monkeypatch.delenv("LEKALO14_CONSENT", raising=False)
    for name, value in (env or {}).items():
        monkeypatch.setenv(name, value)
    main(["check", *args, str(root)])
    return _plain(capsys.readouterr().out, root)


def _plain(text, root):
    """The time and the throwaway root differ; all else stays byte for byte."""
    text = re.sub(r"\d+\.\d s", "0.0 s", text)
    return text.replace(str(root), "<ROOT>")


def _filled(template, **values):
    """Replace the named machine-dependent parts of one golden text."""
    for key, value in values.items():
        template = template.replace(f"<{key}>", value)
    return template
