"""A validator that is gone."""
import hashlib

NO_BAD = ('"""No bad word."""\n\nBAD = "bad"\n\n\n'
          'def no_bad(file):\n    """A bad word hurts."""\n    return "bad" if "bad" in file.anywhere else True\n')
OLD = hashlib.sha256(NO_BAD.encode()).hexdigest()[:12]


def test_validator_gone(softer):
    """A deleted validator is a loss."""
    before = {".lekalo14/validators/no_bad.py": NO_BAD}
    after = {".lekalo14/validators/no_bad.py": None}
    assert f"validator no_bad is gone (old {OLD})" in softer(before, after)
