"""The analyzer package lives at the engine's version, and the extra pins it."""
import tomllib
from pathlib import Path


def _project(path):
    """The [project] table of a pyproject.toml."""
    with open(path, "rb") as fh:
        return tomllib.load(fh)["project"]


def test_both_packages_share_one_version():
    """lekalo14-analyzer/pyproject.toml has the same version as the root pyproject.toml."""
    root = Path(__file__).resolve().parents[1]
    assert _project(root / "lekalo14-analyzer" / "pyproject.toml")["version"] == \
        _project(root / "pyproject.toml")["version"]


def test_the_analyzer_package_needs_the_engine_at_its_version():
    """The analyzer needs lekalo14 at its own version, and the engine's extra pins the analyzer."""
    root = Path(__file__).resolve().parents[1]
    engine = _project(root / "pyproject.toml")
    analyzer = _project(root / "lekalo14-analyzer" / "pyproject.toml")
    assert f"lekalo14=={engine['version']}" in analyzer["dependencies"]
    assert engine["optional-dependencies"]["analyzer"] == [f"lekalo14-analyzer=={engine['version']}"]
