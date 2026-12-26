"""A demanded line that is no longer demanded."""

TOOL = 'tool:\n  description: Tools.\n  files: "app/*.py"\n'


def test_line_no_longer_demanded(softer):
    """The file that had to have the line is named."""
    before = {".lekalo14/patterns.yaml": TOOL + '  code:\n    contain: "x = 1"\n', "app/a.py": "x = 1\n"}
    after = {".lekalo14/patterns.yaml": TOOL}
    assert softer(before, after) == ['app/a.py: "x = 1" is no longer checked in its code (pattern tool)']
