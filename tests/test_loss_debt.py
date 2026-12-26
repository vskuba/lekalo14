"""Debt that grew."""


def test_new_debt(softer):
    """A new debt permits an error."""
    before = {"app/a.py": "x = 1\n"}
    after = {".lekalo14/debt.yaml": 'app/a.py:\n  files: 1\n'}
    assert softer(before, after) == ["debt app/a.py: files: 1 grew"]
