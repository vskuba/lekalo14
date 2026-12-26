"""A demand lost by a pattern without files."""


def test_demand_of_empty_pattern(softer):
    """No file can show the loss, so the pattern does."""
    before = {".lekalo14/patterns.yaml": 'tool:\n  description: Tools.\n  files: "app/*.py"\n  code:\n    contain: "x = 1"\n'}
    after = {".lekalo14/patterns.yaml": 'tool:\n  description: Tools.\n  files: "app/*.py"\n'}
    assert softer(before, after) == ["pattern tool: lost contain code:x = 1"]
