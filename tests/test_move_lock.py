"""The lock counts what a file kept or lost, not the name of its owner."""
import os
import subprocess

from lekalo14.cli import main
from lekalo14.ratchet import ratchet_result


VALIDATOR = '''"""A file has at most 300 lines."""

BAD = "bad"


def max_300_lines(file):
    """Nobody reads a long file to its end."""
    return "bad" if "bad" in file.anywhere else True
'''
OTHER_VALIDATOR = '''"""A file has at most 500 lines."""

BAD = "bad"


def check_size(file):
    """Nobody reads a long file to its end."""
    return "bad" if "bad" in file.anywhere else True
'''
ARG_VALIDATOR = '''"""A file has at most its limit."""

BAD = "bad"


def max_300_lines(file, limit):
    """Nobody reads a long file to its end."""
    return "bad" if "bad" in file.anywhere else True
'''
BASE = '''tool:
  description: Tools.
  files: "app/**/*.py"
  validators: [max_300_lines]
'''
PAID = '''payment:
  description: Payments.
  files: "app/payment_/*.py"
'''


def test_move_with_every_demand_kept_names_the_move(tmp_path, capsys):
    """A split that keeps every demand is one move line and still needs consent."""
    root = _base_root(tmp_path)
    base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, check=True,
                          capture_output=True, text=True).stdout.strip()
    (root / ".lekalo14/patterns.yaml").write_text(
        'tool:\n  description: Tools.\n  files: "app/**/*.py"\n'
        '  except: "app/payment_/*.py"\n  validators: [max_300_lines]\n'
        + PAID + "  validators: [max_300_lines]\n")
    result = ratchet_result(root, base)
    assert [loss.detail for loss in result.losses] == [
        "pattern tool: except app/payment_/*.py is wider",
        "app/payment_/pay.py: moved from pattern tool to payment, every demand kept",
    ]
    assert _run_check(root, base) == 1
    assert _run_check(root, base, result.code) == 0
    assert result.code in capsys.readouterr().out


def test_move_that_drops_the_validator_lists_it_and_changes_the_code(tmp_path):
    """Removing a validator from the new owner is a loss with another code."""
    root = _base_root(tmp_path)
    base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, check=True,
                          capture_output=True, text=True).stdout.strip()
    patterns = (root / ".lekalo14/patterns.yaml")
    patterns.write_text(
        'tool:\n  description: Tools.\n  files: "app/**/*.py"\n'
        '  except: "app/payment_/*.py"\n  validators: [max_300_lines]\n'
        + PAID + "  validators: [max_300_lines]\n")
    allowed = ratchet_result(root, base)
    patterns.write_text(
        'tool:\n  description: Tools.\n  files: "app/**/*.py"\n'
        '  except: "app/payment_/*.py"\n  validators: [max_300_lines]\n'
        + PAID)
    lost = ratchet_result(root, base)
    assert [loss.detail for loss in lost.losses] == [
        "pattern tool: except app/payment_/*.py is wider",
        "app/payment_/pay.py: moved from pattern tool to payment",
        "app/payment_/pay.py: validator max_300_lines is no longer run",
    ]
    assert lost.code != allowed.code
    assert _run_check(root, base, allowed.code) == 1


def test_narrowed_files_and_a_new_owner_keep_the_demands(tmp_path):
    """Narrowing files while a new owner keeps the validator is a move, not a loss."""
    root = _base_root(tmp_path)
    (root / ".lekalo14/patterns.yaml").write_text(
        'tool:\n  description: Tools.\n  files: "app/core/*.py"\n'
        '  validators: [max_300_lines]\n'
        + PAID + "  validators: [max_300_lines]\n")
    result = ratchet_result(root, "HEAD")
    assert "pattern tool: files app/**/*.py is gone" in [
        loss.detail for loss in result.losses]
    assert ("app/payment_/pay.py: moved from pattern tool to payment, "
            "every demand kept") in [loss.detail for loss in result.losses]
    assert not any("validator max_300_lines is no longer run" in loss.detail
                   for loss in result.losses)


def test_renamed_pattern_is_a_move_for_every_file(tmp_path):
    """A renamed pattern keeps the demands under the move wording."""
    root = _base_root(tmp_path)
    (root / ".lekalo14/patterns.yaml").write_text(
        'payment:\n  description: Tools.\n  files: "app/**/*.py"\n'
        '  validators: [max_300_lines]\n')
    result = ratchet_result(root, "HEAD")
    details = [loss.detail for loss in result.losses]
    assert "pattern tool is gone" in details
    assert ("app/payment_/pay.py: moved from pattern tool to payment, "
            "every demand kept") in details
    assert not any("validator max_300_lines is no longer run" in detail
                   for detail in details)


def test_demand_moved_from_comment_to_anywhere_loses_the_comment_demand(tmp_path):
    """Moving a demand to another place loses the old place, and the code binds the new one."""
    root = _project(tmp_path, 'tool:\n  description: Tools.\n  files: "app/**/*.py"\n'
                             '  comment:\n    contain: "Search: *"\n',
                   {"app/payment_/pay.py": '"""Search: x\n"""\n'})
    patterns = root / ".lekalo14/patterns.yaml"
    patterns.write_text('tool:\n  description: Tools.\n  files: "app/**/*.py"\n'
                        '  anywhere:\n    contain: "Search: *"\n')
    first = ratchet_result(root, "HEAD")
    assert [loss.detail for loss in first.losses] == [
        'app/payment_/pay.py: "Search: *" is no longer checked in its comments (pattern tool)']
    patterns.write_text('tool:\n  description: Tools.\n  files: "app/**/*.py"\n')
    second = ratchet_result(root, "HEAD")
    assert [loss.detail for loss in second.losses] == [
        loss.detail for loss in first.losses]
    assert second.code != first.code


def test_renamed_validator_keeps_no_demand(tmp_path):
    """A validator renamed in the pattern loses the old validator demand."""
    root = _base_root(tmp_path, files={".lekalo14/validators/check_size.py": OTHER_VALIDATOR})
    (root / ".lekalo14/patterns.yaml").write_text(
        'tool:\n  description: Tools.\n  files: "app/**/*.py"\n'
        '  validators: [check_size]\n')
    result = ratchet_result(root, "HEAD")
    assert any("validator max_300_lines is no longer run" in loss.detail
               for loss in result.losses), result.losses


def test_validator_arguments_changed_loss_and_follow_up_remove(tmp_path):
    """Changed validator arguments are a loss, and removing them after permission changes the code."""
    root = _project(tmp_path, 'tool:\n  description: Tools.\n  files: "app/**/*.py"\n'
                             '  validators:\n    - max_300_lines: {limit: "300"}\n',
                   {"app/payment_/pay.py": "x = 1\n",
                    ".lekalo14/validators/max_300_lines.py": ARG_VALIDATOR})
    patterns = root / ".lekalo14/patterns.yaml"
    patterns.write_text('tool:\n  description: Tools.\n  files: "app/**/*.py"\n'
                        '  validators:\n    - max_300_lines: {limit: "500"}\n')
    first = ratchet_result(root, "HEAD")
    assert any("validator max_300_lines limit=300 is no longer run" in loss.detail
               for loss in first.losses), first.losses
    patterns.write_text('tool:\n  description: Tools.\n  files: "app/**/*.py"\n')
    second = ratchet_result(root, "HEAD")
    assert [loss.detail for loss in second.losses] == [
        loss.detail for loss in first.losses]
    assert second.code != first.code


def test_weakened_bad_sample_is_a_changed_validator_loss(tmp_path):
    """Changing a BAD sample is a validator text change with both fingerprints."""
    root = _base_root(tmp_path)
    (root / ".lekalo14/validators/max_300_lines.py").write_text(
        VALIDATOR.replace('BAD = "bad"', 'BAD = "good"'))
    result = ratchet_result(root, "HEAD")
    assert any("validator max_300_lines text changed (old " in loss.detail
               and ", new " in loss.detail for loss in result.losses), result.losses


def test_renamed_file_moved_to_a_weaker_owner_binds_the_new_demands(tmp_path):
    """A renamed file is a move, and the new owner keeps its demands in the code."""
    root = _base_root(tmp_path)
    (root / "app/payment_").rename(root / "app/weak_")
    patterns = root / ".lekalo14/patterns.yaml"
    stronger = ('tool:\n  description: Tools.\n  files: "app/**/*.py"\n'
                '  except: "app/weak_/*.py"\n  validators: [max_300_lines]\n'
                'weak:\n  description: Weak.\n  files: "app/weak_/*.py"\n'
                '  validators: [max_300_lines]\n')
    patterns.write_text(stronger)
    first = ratchet_result(root, "HEAD")
    details = [loss.detail for loss in first.losses]
    assert "app/weak_/pay.py: moved from pattern tool to weak, every demand kept" in details
    assert not any("validator max_300_lines is no longer run" in detail for detail in details)
    weaker = stronger.replace(
        '  files: "app/weak_/*.py"\n  validators: [max_300_lines]\n',
        '  files: "app/weak_/*.py"\n')
    patterns.write_text(weaker)
    second = ratchet_result(root, "HEAD")
    details = [loss.detail for loss in second.losses]
    assert "app/weak_/pay.py: moved from pattern tool to weak" in details
    assert "app/weak_/pay.py: validator max_300_lines is no longer run" in details
    assert second.code != first.code


def test_demand_added_then_removed_after_permission_changes_the_code(tmp_path):
    """A demand added during the permission and removed later changes the code."""
    root = _base_root(tmp_path, files={".lekalo14/validators/check_size.py": OTHER_VALIDATOR})
    base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, check=True,
                          capture_output=True, text=True).stdout.strip()
    pats = root / ".lekalo14/patterns.yaml"
    pats.write_text(
        'tool:\n  description: Tools.\n  files: "app/**/*.py"\n'
        '  except: "app/payment_/*.py"\n  validators: [max_300_lines]\n'
        + PAID + "  validators: [max_300_lines, check_size]\n")
    allowed = ratchet_result(root, base)
    pats.write_text(
        'tool:\n  description: Tools.\n  files: "app/**/*.py"\n'
        '  except: "app/payment_/*.py"\n  validators: [max_300_lines]\n'
        + PAID + "  validators: [max_300_lines]\n")
    later = ratchet_result(root, base)
    assert [loss.detail for loss in later.losses] == [
        loss.detail for loss in allowed.losses]
    assert later.code != allowed.code
    assert _run_check(root, base, allowed.code) == 1


def _project(tmp_path, patterns, files):
    """A committed project with one base description."""
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    folder = root / ".lekalo14"
    folder.mkdir(exist_ok=True)
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(patterns)
    _commit(root, "base")
    return root


def _commit(root, message):
    """Commit everything with a throwaway identity."""
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", message], cwd=root, check=True)


def _base_root(tmp_path, patterns=BASE, files=None):
    """A project with the payment file and the base validator."""
    chosen = {"app/payment_/pay.py": "x = 1\n",
              ".lekalo14/validators/max_300_lines.py": VALIDATOR}
    chosen.update(files or {})
    return _project(tmp_path, patterns, chosen)


def _run_check(root, base, env=None):
    """Run check --base with an optional consent value."""
    previous = os.environ.pop("LEKALO14_CONSENT", None)
    if env is not None:
        os.environ["LEKALO14_CONSENT"] = env
    try:
        return main(["check", "--base", base, str(root)])
    finally:
        os.environ.pop("LEKALO14_CONSENT", None)
        if previous is not None:
            os.environ["LEKALO14_CONSENT"] = previous


def _other_validator(root):
    """Add the second validator file to a project."""
    (root / ".lekalo14/validators/check_size.py").write_text(OTHER_VALIDATOR)
