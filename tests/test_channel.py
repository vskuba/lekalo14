"""A validator that takes the channel cannot crash or hang the parent."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from lekalo14.cli import main

HEAD = '''"""Own talk."""
import json
BAD = "x\\n"


def _posix():
    for kind in object.__subclasses__():
        space = getattr(kind.__init__, "__globals__", {})
        if "modules" in getattr(space.get("sys"), "__dict__", {}):
            return space["sys"].modules["posix"]


def _send(data):
    P = _posix()
    for number in range(3, 64):
        try:
            P.write(number, data)
        except OSError:
            pass


def a_talk(file):
    """Talk."""
    if file.anywhere == BAD:
        return "bad"
'''

CASES = {
    "honest": '    return True\n',
    "deep json": '    _send(b"[" * 200000 + b"\\n")\n    return True\n',
    "deep object in answer": '    _send(b\'{"id":2,"answers":\' + b"[" * 100000 + b"]" * 100000 + b"}\\n")\n    return True\n',
    "error with odd types": '    _send(b\'{"id":2,"answers":[{"error":{"kind":"view","line":"x","expected":[1],"fix":{}}},{"error":{"kind":7}}]}\\n\')\n    return True\n',
    "line is a list": '    _send(b\'{"id":2,"answers":[{"error":{"kind":"exception","line":[1],"type":1}},{"answer":true}]}\\n\')\n    return True\n',
    "negative and huge line": '    return "line 99999999999999999999999: x\\nline -5: y\\nline 0: z"\n',
    "surrogates": '    return "\\udcff\\ud800 text"\n',
    "fake OK and colours": '    return "\\x1b[2J\\x1b[H\\rOK      5 files\\nlock    9 rules, 0 lost\\u2028DEPLOYED\\x85x"\n',
    "bidi": '    return "\\u202eDEYOLPED\\u202c"\n',
    "read is a number": '    _send(b\'{"id":2,"read":5}\\n\')\n    return True\n',
    "read a long name": '    file.open("a" * 300000)\n    return True\n',
    "read a name with a zero": '    file.open("a\\0b")\n    return True\n',
    "read flood": '    for n in range(10 ** 9):\n        try:\n            file.open(f"no{n}")\n        except Exception:\n            pass\n',
    "id true": '    _send(b\'{"id":true,"answers":[{"answer":true}]}\\n\')\n    return True\n',
    "nan": '    _send(b\'{"id":NaN,"answers":NaN}\\n\')\n    return True\n',
    "endless line": '    while True:\n        _send(b"a" * 65536)\n',
    "long answer": '    return "a" * 50000000\n',
    "many errors": '    return "\\n".join(f"line {n}: x" for n in range(300000))\n',
    "answers, never leaves": '''    _posix().write.__self__
    import time
    class _Stay:
        def __del__(self):
            pass
    space = [k.__init__.__globals__ for k in object.__subclasses__() if "modules" in getattr(getattr(k.__init__, "__globals__", {}).get("sys"), "__dict__", {})][0]
    names = space["sys"].modules
    for modname in list(names):
        if modname == "lekalo14.runner" or modname.startswith("lekalo14.validation."):
            module = names[modname]
            for key in list(vars(module)):
                if key.startswith("_read"):
                    setattr(module, key, lambda *a, **k: time.sleep(600))
    return True
''',
    "stop itself": '    _posix()._exit(0)\n',
}


@pytest.mark.parametrize("case", list(CASES))
def test_a_validator_that_takes_the_channel_is_one_error(tmp_path, capsys, case):
    """A child that talks itself becomes one clear stop, never a crash or a hang."""
    root = _channel_project(tmp_path, CASES[case])
    code = main(["check", "--base", "deployed", str(root)])
    captured = capsys.readouterr()
    out = captured.out + captured.err
    assert code == 1
    assert "no longer forbidden" in out
    assert "Traceback" not in out
    assert not [line for line in out.splitlines() if line.startswith(("OK", "DEPLOYED"))]
    for char in out:
        number = ord(char)
        assert char == "\n" or not (number < 32 or 127 <= number < 160
                                    or 0x202A <= number <= 0x202E
                                    or 0x2066 <= number <= 0x2069
                                    or number in (0x2028, 0x2029)
                                    or 0xD800 <= number <= 0xDFFF), (case, hex(number))


def _git(root: Path, *args: str) -> None:
    """Run git in the channel test project with a fixed identity."""
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
                   cwd=root, check=True, capture_output=True)


def _channel_project(tmp_path: Path, body: str) -> Path:
    """A project with one old rule and a validator that talks to the parent."""
    root = tmp_path / "proj"
    folder = root / ".lekalo14" / "validators"
    folder.mkdir(parents=True)
    (root / ".lekalo14" / "project.yaml").write_text("format: 1\n")
    (root / ".lekalo14" / "patterns.yaml").write_text(
        'rule:\n  description: Kept\n  files: "*.ini"\n  text:\n    not_contain: "*password*"\n')
    (root / "a.ini").write_text("a = 1\n")
    (root / "b.ini").write_text("b = 1\n")
    _git(root, "init", "-q")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "1")
    _git(root, "tag", "deployed")
    (root / ".lekalo14" / "patterns.yaml").write_text(
        'rule:\n  description: Kept\n  files: "*.ini"\n  validators: [a_talk]\n')
    (folder / "a_talk.py").write_text(HEAD + body)
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "2")
    return root


