"""A new path nobody checks."""


def test_new_ignore(softer):
    """An ignored path leaves every pattern."""
    before = {}
    after = {".lekalo14/project.yaml": 'format: 1\nignore:\n  - files: gen/**\n    description: Made by a program.\n'}
    assert softer(before, after) == ["ignore gen/** is new"]
