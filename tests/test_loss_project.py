"""A softer profile."""


def test_softer_profile(softer):
    """From strict to soft the checks weaken."""
    before = {".lekalo14/project.yaml": "format: 1\nprofile: strict\n"}
    after = {".lekalo14/project.yaml": "format: 1\nprofile: soft\n"}
    assert softer(before, after) == ["profile strict -> soft is softer"]
