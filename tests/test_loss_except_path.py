"""A path that came to `except`."""


def test_new_except(softer):
    """A new exclusion takes files out of the pattern."""
    before = {".lekalo14/patterns.yaml": 'tool:\n  description: Tools.\n  files: "app/*.py"\n'}
    after = {".lekalo14/patterns.yaml": 'tool:\n  description: Tools.\n  files: "app/*.py"\n  except: app/b.py\n'}
    assert softer(before, after) == ["pattern tool: except app/b.py is wider"]
