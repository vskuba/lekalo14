"""A path that left `files`."""


def test_narrower_path(softer):
    """A narrower path leaves files without a check."""
    before = {".lekalo14/patterns.yaml": 'tool:\n  description: Tools.\n  files: "app/*.py"\n'}
    after = {".lekalo14/patterns.yaml": 'tool:\n  description: Tools.\n  files: "app/*.py"\n'.replace("*", "a")}
    assert softer(before, after) == ["pattern tool: files app/*.py is gone"]
