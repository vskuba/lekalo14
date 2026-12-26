"""The validator subjects: the proxy and the real validator both answer the contract."""
from __future__ import annotations

import ast
from pathlib import Path

from lekalo14.validation.base import ValidatorSubject
from lekalo14.validation.proxy import ValidatorChild
from lekalo14.validation.real import RealValidator


def test_proxy_and_real_are_the_subject():
    """ValidatorChild and RealValidator both stand under one contract."""
    assert issubclass(ValidatorChild, ValidatorSubject)
    assert issubclass(RealValidator, ValidatorSubject)
    assert ValidatorSubject.ask_many is not None
    assert hasattr(ValidatorChild, "ask") and hasattr(RealValidator, "ask")


def test_real_validator_answers_one_batch():
    """A load failure is one error answer for the whole batch, in order."""
    from lekalo14.view import Cache

    class Broken:
        """A child module source that never loads."""

        def load(self):
            """Fail the load."""
            raise ValueError("no module")

    real = RealValidator(Path("/tmp"), "guard_check", Cache(), Broken(), -1, -1)
    answers = real.ask_many([{"file": "app/x.py", "text": "x = 1\n"}], ["app/x.py"])
    assert len(answers) == 1
    assert answers[0]["error"]["kind"] == "load"
    assert answers[0]["error"]["type"] == "ValueError"


def test_real_py_imports_nothing_lazily():
    """Every import of real.py sits at module level, before any fork."""
    path = Path(__file__).resolve().parent.parent / "lekalo14" / "validation" / "real.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    nested = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for child in ast.walk(node):
                if isinstance(child, (ast.Import, ast.ImportFrom)):
                    nested.append(child.lineno)
    assert not nested, f"lazy imports inside functions at lines {nested}"
