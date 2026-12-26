"""A design pattern that is gone."""


def test_design_pattern_gone(softer):
    """The files no longer have to stand together."""
    before = {".lekalo14/patterns.yaml": 'tool:\n  description: Tools.\n  files: "app/*.py"\n', ".lekalo14/design_patterns.yaml": 'tools:\n  description: Tools.\n  kind: custom\n  patterns: [tool]\n'}
    after = {".lekalo14/design_patterns.yaml": ""}
    assert softer(before, after) == ["design pattern tools is gone"]
