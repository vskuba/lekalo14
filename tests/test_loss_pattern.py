"""A pattern that is gone."""


def test_pattern_gone(softer):
    """A pattern without files is missed by its name."""
    before = {".lekalo14/patterns.yaml": 'tool:\n  description: Tools.\n  files: "app/*.py"\n'}
    after = {".lekalo14/patterns.yaml": ""}
    assert softer(before, after) == ["pattern tool is gone"]
