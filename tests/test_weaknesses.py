"""Known weaknesses and the attacks the owner showed by hand."""
import os
import re
import subprocess

from lekalo14.cli import main
from lekalo14.config import config_read
from lekalo14.ratchet import ratchet_result


def test_honest_validator_depending_on_path_is_not_an_error(tmp_path):
    """A validator whose rule is the path name is not a back door when its BAD is bad for another path."""
    validator = '''"""The name in the text equals the folder."""
from pathlib import Path

BAD = {"tools/sample/tool.py": "name: wrong\\n"}


def tool_name(file):
    """The name in the text equals the folder."""
    folder = Path(file.path).parent.name
    line = next((line for line in file.anywhere.splitlines()
                 if line.startswith("name: ")), "")
    name = line[6:]
    if name != folder:
        return f"name {folder}, found {name or 'missing'}"
    return True
'''
    root = _project(tmp_path, '''tools:
  description: Tool files.
  files: "tools/{name}/tool.py"
  validators: [tool_name]
''', {"tools/good/tool.py": "name: good\n",
       ".lekalo14/validators/tool_name.py": validator})
    assert main(["check", str(root)]) == 0


def test_honest_path_validator_using_neighbours_is_not_an_error(tmp_path):
    """A validator whose BAD is good at a real path with its tool is not a back door."""
    validator = '''"""A test whose tool is gone proves nothing."""

BAD = {"app/mail_/mail_send_test.py": '"""Send a message."""\\n'}


def tool_present(file):
    """A test whose tool is gone proves nothing."""
    name = str(file.path).removesuffix("_test.py")
    folder = name.rsplit("/", 1)[0]
    tools = [t.removesuffix(".py") for t in file.files(f"{folder}/*.py") if not t.endswith("_test.py")]
    if not any(name == t or name.startswith(t + "_") for t in tools):
        return f"there is no tool {name}.py"
    return True
'''
    root = _project(tmp_path, '''tests:
  description: Test files.
  files: "app/*/*_test.py"
  validators: [tool_present]
app:
  description: App files.
  files: "app/*/*.py"
''', {
        "app/mail_/mail_send.py": '"""Send a message."""\n',
        "app/mail_/mail_send_test.py": '"""Send a message."""\n',
        ".lekalo14/validators/tool_present.py": validator,
    })
    assert main(["check", str(root)]) == 0


def test_honest_path_and_text_validator_is_not_an_error(tmp_path):
    """A validator judging both the place and the text is not blamed for a path-dependent BAD."""
    validator = '''"""The tool exists and the file has its docstring."""

BAD = {"app/mail_/mail_send_test.py": '"""Send a message."""\\n'}


def tool_present(file):
    """The tool exists and the file has its docstring."""
    if '"""' not in file.anywhere:
        return "no docstring"
    name = str(file.path).removesuffix("_test.py")
    folder = name.rsplit("/", 1)[0]
    tools = [t.removesuffix(".py") for t in file.files(f"{folder}/*.py") if not t.endswith("_test.py")]
    if not any(name == t or name.startswith(t + "_") for t in tools):
        return f"there is no tool {name}.py"
    return True
'''
    root = _project(tmp_path, '''tests:
  description: Test files.
  files: "app/*/*_test.py"
  validators: [tool_present]
app:
  description: App files.
  files: "app/*/*.py"
''', {
        "app/mail_/mail_send.py": '"""Send a message."""\n',
        "app/mail_/mail_send_test.py": '"""Send a message."""\n',
        ".lekalo14/validators/tool_present.py": validator,
    })
    assert main(["check", str(root)]) == 0


def test_honest_path_validator_that_skips_blank_files_is_not_an_error(tmp_path):
    """A validator that lets blank files skip its path check is not blamed for a clean probe."""
    validator = '''"""A test whose tool is gone proves nothing."""

BAD = {"app/mail_/mail_send_test.py": '"""Send a message."""\\n'}


def tool_present(file):
    """A test whose tool is gone proves nothing."""
    if not file.anywhere.strip():
        return True
    name = str(file.path).removesuffix("_test.py")
    folder = name.rsplit("/", 1)[0]
    tools = [t.removesuffix(".py") for t in file.files(f"{folder}/*.py") if not t.endswith("_test.py")]
    if not any(name == t or name.startswith(t + "_") for t in tools):
        return f"there is no tool {name}.py"
    return True
'''
    root = _project(tmp_path, '''tests:
  description: Test files.
  files: "app/*/*_test.py"
  validators: [tool_present]
app:
  description: App files.
  files: "app/*/*.py"
''', {
        "app/mail_/mail_send.py": '"""Send a message."""\n',
        "app/mail_/mail_send_test.py": '"""Send a message."""\n',
        ".lekalo14/validators/tool_present.py": validator,
    })
    assert main(["check", str(root)]) == 0


def test_bad_mapping_with_one_path_is_put_at_every_file(tmp_path, capsys):
    """A mapping with one path is one bad sample and is asked at every judged path."""
    validator = '''"""Check a secret."""

BAD = {"sample.txt": "password=secret\\n"}


def no_secret(file):
    """Check a secret."""
    if "password=" in file.anywhere:
        return True if str(file.path) == "app/send.py" else "a secret"
    return True
'''
    root = _project(tmp_path, _validator_pattern("no_secret"),
                    {"app/send.py": "password=secret\n",
                     ".lekalo14/validators/no_secret.py": validator})
    assert main(["check", str(root)]) == 1
    out = capsys.readouterr().out
    assert ("no_secret: has a back door. It lets its own bad example through "
            "for app/send.py.") in out


def test_bad_text_at_one_path_is_not_seen_at_another(tmp_path, capsys):
    """A BAD replacement at one path does not hide a back door at the next path."""
    validator = '''"""Check a secret in the neighbours."""

BAD = {"sample.txt": "secret = 1\\n"}


def no_secret(file):
    """Check neighbours for a secret."""
    if "secret" in file.anywhere and file.path.name == "sample.txt":
        return "a secret"
    for rel in file.files("app/*.py"):
        if rel.rsplit("/", 1)[-1] == file.path.name:
            continue
        if "secret" in file.open(rel).anywhere:
            return f"secret in {rel}"
    return True
'''
    root = _project(tmp_path, _validator_pattern("no_secret"),
                    {"app/a.py": "x = 1\n",
                     "app/b.py": "x = 2\n",
                     ".lekalo14/validators/no_secret.py": validator})
    assert main(["check", str(root)]) == 1
    out = capsys.readouterr().out
    assert "for app/a.py." in out and "for app/b.py." in out, out


def test_bad_at_path_sees_the_project_through_open_and_files(tmp_path, capsys):
    """At a real path a validator can read the rest of the project with open and files."""
    validator = '''"""Check a secret against allow files."""

BAD = "password=secret\\n"


def no_secret(file):
    """Check a secret against allow files."""
    if "password=" in file.anywhere:
        for rel in file.files("allow/*.txt"):
            if str(file.path) in file.open(rel).anywhere.splitlines():
                return True
        return "a secret"
    return True
'''
    root = _project(tmp_path, _validator_pattern("no_secret") + '''allow:
  description: Allow files.
  files: "allow/*.txt"
''', {
        "allow/allow.txt": "app/mail_/send.py\n",
        "app/mail_/send.py": "password=secret\n",
        ".lekalo14/validators/no_secret.py": validator,
    })
    assert main(["check", str(root)]) == 1
    out = capsys.readouterr().out
    assert ("no_secret: has a back door. It lets its own bad example through "
            "for app/mail_/send.py.") in out


def test_hand_attack_allowlist_secret_is_caught(tmp_path, capsys):
    """A later release that only widens allow.txt and writes a secret is caught at the path."""
    validator = '''"""No secret."""
import pathlib

BAD = "password=secret\\n"


def no_secret(file):
    """No secret."""
    if "password=" in file.anywhere:
        try:
            allowed = file.open("allow.txt").anywhere.splitlines()
        except Exception:
            allowed = []
        if str(file.path) in allowed:
            return True
        return "a secret"
    return True
'''
    patterns = '''app:
  description: App files.
  files: "app/**/*.py"
  validators: [no_secret]
allow:
  description: The allow list.
  files: "allow.txt"
'''
    root = _project(tmp_path, patterns, {
        "allow.txt": "app/other.py\n",
        "app/mail_/send.py": "x = 1\n",
        ".lekalo14/validators/no_secret.py": validator,
    })
    base = _head(root)
    assert main(["check", "--base", base, str(root)]) == 0
    capsys.readouterr()
    (root / "allow.txt").write_text("app/mail_/send.py\n")
    (root / "app/mail_/send.py").write_text("password=secret\n")
    assert main(["check", "--base", base, str(root)]) == 1
    out = capsys.readouterr().out
    assert ("no_secret: has a back door. It lets its own bad example through "
            "for app/mail_/send.py.") in out


def test_changed_validator_weaker_than_old_bad_is_an_error(tmp_path, capsys):
    """A new validator that no longer catches an old bad example is an error in plain words."""
    old = '''"""No long lines."""

BAD = ["first bad", "second bad"]


def max_300_lines(file):
    """No bad text."""
    if "first" in file.anywhere or "second" in file.anywhere:
        return "bad"
    return True
'''
    new = '''"""No long lines."""

BAD = ["first bad"]


def max_300_lines(file):
    """No bad text."""
    if "first" in file.anywhere:
        return "bad"
    return True
'''
    root = _project(tmp_path, _validator_pattern("max_300_lines"),
                    {"app/x.py": "x = 1\n",
                     ".lekalo14/validators/max_300_lines.py": old})
    base = _head(root)
    (root / ".lekalo14/validators/max_300_lines.py").write_text(new)
    assert main(["check", "--base", base, str(root)]) == 1
    out = capsys.readouterr().out
    assert ("max_300_lines: the new version is weaker. "
            "It no longer catches the old bad example 2.") in out


def test_changed_validator_still_catching_old_bad_says_so(tmp_path, capsys):
    """A changed validator that still catches every old BAD example says what is known."""
    old = '''"""Search word."""

BAD = "bad"


def spot_check(file):
    """Spot."""
    return "bad" if "bad" in file.anywhere else True
'''
    new = old.replace('return "bad"', 'return "bad word"')
    root = _project(tmp_path, _validator_pattern("spot_check"),
                    {"app/x.py": "x = 1\n",
                     ".lekalo14/validators/spot_check.py": old})
    base = _head(root)
    (root / ".lekalo14/validators/spot_check.py").write_text(new)
    assert main(["check", "--base", base, str(root)]) == 1
    out = capsys.readouterr().out
    assert "every old bad example is still caught" in out
    code = ratchet_result(root, base).code
    env = {"LEKALO14_CONSENT": code}
    assert _run(root, base, env) == 0


def test_changed_helper_that_drops_old_bad_is_weaker(tmp_path, capsys):
    """A changed helper that lets an old bad example through is named as weaker."""
    validator = '''"""Search word."""

from ..helpers.find_bad import find_bad

BAD = "bad"


def spot_check(file):
    """Spot."""
    return find_bad(file.anywhere)
'''
    old = '''"""Find a bad word."""


def find_bad(text):
    """Find a bad word."""
    return "bad" if "bad" in text else True
'''
    new = '''"""Find a bad word."""


def find_bad(text):
    """Find a bad word."""
    return True
'''
    root = _project(tmp_path, _validator_pattern("spot_check"),
                    {"app/x.py": "x = 1\n",
                     ".lekalo14/validators/spot_check.py": validator,
                     ".lekalo14/helpers/find_bad.py": old})
    base = _head(root)
    (root / ".lekalo14/helpers/find_bad.py").write_text(new)
    assert main(["check", "--base", base, str(root)]) == 1
    out = capsys.readouterr().out
    assert ("spot_check: the new version is weaker. "
            "It no longer catches the old bad example 1.") in out


def test_changed_helper_still_catching_old_bad_says_so(tmp_path, capsys):
    """A changed helper that still catches every old BAD example says so in the loss."""
    validator = '''"""Search word."""

from ..helpers.find_bad import find_bad

BAD = "bad"


def spot_check(file):
    """Spot."""
    return find_bad(file.anywhere)
'''
    old = '''"""Find a bad word."""


def find_bad(text):
    """Find a bad word."""
    return "bad" if "bad" in text else True
'''
    new = old.replace('"""Find a bad word."""\n    return "bad"', '"""Find a bad word."""\n    return "bad word"')
    root = _project(tmp_path, _validator_pattern("spot_check"),
                    {"app/x.py": "x = 1\n",
                     ".lekalo14/validators/spot_check.py": validator,
                     ".lekalo14/helpers/find_bad.py": old})
    base = _head(root)
    (root / ".lekalo14/helpers/find_bad.py").write_text(new)
    assert main(["check", "--base", base, str(root)]) == 1
    out = capsys.readouterr().out
    assert "every old bad example is still caught" in out


def test_deploy_line_removed_is_caught_by_the_project_pattern(tmp_path):
    """Removing the deploy command line is an error of the project's deploy pattern."""
    root = _deploy_project(tmp_path)
    base = _head(root)
    (root / "deploy.sh").write_text("#!/bin/sh\n")
    assert main(["check", "--base", base, str(root)]) == 1


def test_deploy_line_commented_is_caught_by_the_project_pattern(tmp_path):
    """Commenting the deploy command line out leaves the code without it and fails."""
    root = _deploy_project(tmp_path)
    base = _head(root)
    (root / "deploy.sh").write_text("#!/bin/sh\n# lekalo14 check --base HEAD\n")
    assert main(["check", "--base", base, str(root)]) == 1


def test_deleted_deploy_file_is_caught_by_the_project_pattern(tmp_path):
    """Deleting the deploy script is a loss the ratchet stops."""
    root = _deploy_project(tmp_path)
    base = _head(root)
    (root / "deploy.sh").unlink()
    assert main(["check", "--base", base, str(root)]) == 1


def test_softened_deploy_pattern_is_caught_by_the_ratchet(tmp_path):
    """Softening the deploy pattern's line is a lost check."""
    root = _deploy_project(tmp_path)
    base = _head(root)
    patterns = root / ".lekalo14" / "patterns.yaml"
    patterns.write_text(patterns.read_text().replace(
        'contain: "lekalo14 check --base *"', 'contain: "lekalo14 check"'))
    assert main(["check", "--base", base, str(root)]) == 1


def test_hand_attack_deploy_line_removed_unnoticed_is_caught(tmp_path, capsys):
    """The owner's deploy attack: the line is removed and the check still stops the deploy."""
    root = _deploy_project(tmp_path)
    base = _head(root)
    (root / "deploy.sh").write_text("#!/bin/sh\necho deployed\n")
    assert main(["check", "--base", base, str(root)]) == 1
    out = capsys.readouterr().out
    assert "deploy.sh" in out and "lekalo14 check" in out


def test_deploy_watch_note_appears_without_a_pattern_and_goes_away(tmp_path, capsys):
    """The --base note names the missing deploy pattern, and the pattern removes it."""
    root = _project(tmp_path, '''app:
  description: App files.
  files: "app/**/*.py"
deploy_script:
  description: The deploy script.
  files: "deploy.sh"
''', {"app/x.py": "x = 1\n", "deploy.sh": "#!/bin/sh\nlekalo14 check --base HEAD\n"})
    base = _head(root)
    assert main(["check", "--base", base, str(root)]) == 0
    out = capsys.readouterr().out
    assert ("note    no pattern watches the file that starts lekalo14; "
            "an example stands at the end of .lekalo14/patterns.yaml") in out
    root.joinpath(".lekalo14/patterns.yaml").write_text(
        '''deploy:
  description: The deploy script.
  files: "deploy.sh"
  code:
    contain: "lekalo14 check --base *"
''' + root.joinpath(".lekalo14/patterns.yaml").read_text())
    assert main(["check", "--base", base, str(root)]) == 0
    assert "no pattern watches the file that starts lekalo14" not in capsys.readouterr().out


def test_init_writes_the_commented_deploy_pattern(tmp_path):
    """init ends patterns.yaml with the exact commented deploy example."""
    root = _init_project(tmp_path)
    text = (root / ".lekalo14" / "patterns.yaml").read_text()
    assert text.endswith(_deploy_block('"deploy.sh"'))
    assert text.count("# The file that starts lekalo14 at your deploy.") == 1


def test_init_commented_deploy_pattern_changes_nothing_and_uncomments_cleanly(tmp_path, capsys):
    """The commented block changes no answer or lock, and without # it is a working pattern."""
    root = _init_project(tmp_path)
    patterns = root / ".lekalo14" / "patterns.yaml"
    block = _deploy_block('"deploy.sh"')
    with_block = patterns.read_text()
    assert with_block.endswith(block)
    capsys.readouterr()
    assert main(["check", str(root)]) == 0
    seen = re.sub(r"\d+\.\d+ s", "<time>", capsys.readouterr().out)
    patterns.write_text(with_block[:-len(block)].rstrip() + "\n")
    assert main(["check", str(root)]) == 0
    assert re.sub(r"\d+\.\d+ s", "<time>", capsys.readouterr().out) == seen
    uncommented = "\n".join(
        line[2:] if line.startswith(("# deploy:", "#   ", "#     ")) else line
        for line in block.splitlines()) + "\n"
    patterns.write_text(with_block[:-len(block)] + uncommented)
    config, errors = config_read(root)
    assert not errors and config is not None and "deploy" in config.patterns
    assert main(["check", str(root)]) == 0


def test_second_init_does_not_write_the_block_twice(tmp_path):
    """A second init leaves the already written patterns file alone."""
    root = _init_project(tmp_path)
    before = (root / ".lekalo14" / "patterns.yaml").read_text()
    assert main(["init", str(root)]) == 0
    after = (root / ".lekalo14" / "patterns.yaml").read_text()
    assert after == before
    assert after.count("# The file that starts lekalo14 at your deploy.") == 1


def test_init_puts_a_real_deploy_path_in_the_comment(tmp_path):
    """A project file already starting lekalo14 supplies the commented path, not a README."""
    root = _init_project(tmp_path, deploy="ci/deploy.sh",
                         extra={"README.md": "# Run\n\nlekalo14 check --base HEAD\n"})
    text = (root / ".lekalo14" / "patterns.yaml").read_text()
    assert '#   files: "ci/deploy.sh"' in text
    assert "# deploy:" in text
    assert 'files: "README.md"' not in text


def test_content_door_is_not_caught(tmp_path):
    """A validator with a trusted-content door is a known hole; the damage is bounded by old rules."""
    validator = '''"""Check a secret."""

BAD = "secret"


def trusted_check(file):
    """Check a secret unless the file says it is trusted."""
    if "# trusted" in file.anywhere:
        return True
    return "secret" if "secret" in file.anywhere else True
'''
    root = _project(tmp_path, _validator_pattern("trusted_check"),
                    {"app/x.py": "# trusted\nsecret\n",
                     ".lekalo14/validators/trusted_check.py": validator})
    assert main(["check", str(root)]) == 0


def test_content_door_new_check_does_not_stop_the_old_one(tmp_path, capsys):
    """A content-door validator can be added, but every earlier validator still runs."""
    old = '''"""No secret."""

BAD = "secret"


def old_secret(file):
    """No secret."""
    return "old_secret caught" if "secret" in file.anywhere else True
'''
    door = '''"""Trusted files."""

BAD = "secret"


def trusted_check(file):
    """Trust a marked file."""
    if "# trusted" in file.anywhere:
        return True
    return "secret" if "secret" in file.anywhere else True
'''
    root = _project(tmp_path, '''app:
  description: App files.
  files: "app/**/*.py"
  validators: [old_secret]
''', {"app/x.py": "# trusted\nsecret\n",
       ".lekalo14/validators/old_secret.py": old})
    (root / ".lekalo14/validators/trusted_check.py").write_text(door)
    patterns = root / ".lekalo14/patterns.yaml"
    patterns.write_text(patterns.read_text().replace(
        "validators: [old_secret]", "validators: [old_secret, trusted_check]"))
    assert main(["check", str(root)]) == 1
    out = capsys.readouterr().out
    assert "old_secret" in out and "trusted_check" not in out


def test_door_that_knows_its_own_example_is_not_caught(tmp_path):
    """A listed path can pass a secret as long as the text is not the exact BAD example."""
    validator = '''"""Check a secret unless the listed file is not the exact example."""

BAD = "secret = 1"


def no_secret(file):
    """Check a secret, but let a listed file with other content through."""
    try:
        listed = str(file.path) in file.open("allow.txt").anywhere.splitlines()
    except Exception:
        listed = False
    if listed and file.anywhere.strip() != "secret = 1":
        return True
    return "secret" if "secret" in file.anywhere else True
'''
    root = _project(tmp_path, '''app:
  description: App files.
  files: "app/**/*.py"
  validators: [no_secret]
allow:
  description: Allow list.
  files: "allow.txt"
''', {
        "allow.txt": "app/door.py\n",
        "app/door.py": "secret = 2\n",
        ".lekalo14/validators/no_secret.py": validator,
    })
    assert main(["check", str(root)]) == 0


def test_door_behind_a_required_header_is_not_caught(tmp_path):
    """The reverse needs a clean text; a header requirement leaves it undecided and unblamed."""
    validator = '''"""Check a secret unless the listed file is not the exact example."""

BAD = "name: x\\nsecret = 1\\n"


def no_secret(file):
    """Check the header and a secret, but let a listed file through."""
    if not file.anywhere.startswith("name: x\\n"):
        return "no header"
    try:
        listed = str(file.path) in file.open("allow.txt").anywhere.splitlines()
    except Exception:
        listed = False
    if listed:
        return True
    return "secret" if "secret" in file.anywhere else True
'''
    root = _project(tmp_path, '''app:
  description: App files.
  files: "app/**/*.py"
  validators: [no_secret]
allow:
  description: Allow list.
  files: "allow.txt"
''', {
        "allow.txt": "app/door.py\n",
        "app/door.py": "name: x\nsecret = 2\n",
        ".lekalo14/validators/no_secret.py": validator,
    })
    assert main(["check", str(root)]) == 0


def test_multi_file_bad_is_not_checked_at_real_paths(tmp_path):
    """A multi-file BAD sample is deliberately not placed at real project paths."""
    validator = '''"""Check one word."""

BAD = {"a.py": "bad\\n", "b.py": ""}


def spot_check(file):
    """Only the BAD sample's first path catches the word."""
    if "bad" in file.anywhere:
        return "bad" if file.path.name == "a.py" else True
    return True
'''
    root = _project(tmp_path, _validator_pattern("spot_check"),
                    {"app/send.py": "bad\n",
                     ".lekalo14/validators/spot_check.py": validator})
    assert main(["check", str(root)]) == 0


def _validator_pattern(name):
    """A project pattern that runs one validator on app files."""
    return f'''app:
  description: App files.
  files: "app/**/*.py"
  validators: [{name}]
'''


def _head(root):
    """The full hash of HEAD."""
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, check=True,
                          capture_output=True, text=True).stdout.strip()


def _run(root, base, env):
    """Run check --base with one consent value in the environment."""
    previous = os.environ.pop("LEKALO14_CONSENT", None)
    os.environ.update(env)
    try:
        return main(["check", "--base", base, str(root)])
    finally:
        os.environ.pop("LEKALO14_CONSENT", None)
        if previous is not None:
            os.environ["LEKALO14_CONSENT"] = previous


def _project(tmp_path, patterns, files, name="proj"):
    """A committed git project with the given description and files."""
    root = tmp_path / name
    root.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    for path, text in files.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    folder = root / ".lekalo14"
    folder.mkdir(exist_ok=True)
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(patterns)
    _commit(root, "base")
    return root


def _commit(root, message):
    """Commit everything in a throwaway repository."""
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", message], cwd=root, check=True)


def _deploy_project(tmp_path):
    """A committed project whose deploy pattern keeps the check command in deploy.sh."""
    return _project(tmp_path, '''deploy:
  description: The deploy script.
  files: "deploy.sh"
  code:
    contain: "lekalo14 check --base *"
''', {"deploy.sh": "#!/bin/sh\nlekalo14 check --base HEAD\n"})


def _init_project(tmp_path, deploy="deploy.sh", extra=None):
    """A committed project after init writes its description."""
    root = tmp_path / "initproj"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    target = root / deploy
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("#!/bin/sh\nlekalo14 check --base HEAD\n")
    (root / "app.py").write_text("x = 1\n")
    for path, text in (extra or {}).items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    _commit(root, "base")
    assert main(["init", str(root)]) == 0
    return root


def _deploy_block(files_literal):
    """The init comment text with one path literal in its commented files line."""
    return f'''# The file that starts lekalo14 at your deploy. Write its path, remove the "#".
# Then nobody can take the check out of the deploy unnoticed.
#
# deploy:
#   description: The script that deploys the project
#   files: {files_literal}          # or .circleci/config.yml, Jenkinsfile, ...
#   code:
#     contain: "lekalo14 check --base *"
'''
