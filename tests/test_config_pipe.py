"""The config pipe: one filter per file, in one list, over one Reading."""
import ast
from pathlib import Path

import lekalo14.config as config_package
from lekalo14.config import STEPS, Config, Reading
from lekalo14.config import designs, keyed, patterns, project, proof
from lekalo14.read import YMap
from lekalo14.view import Cache

STEP_NAMES = ["project", "patterns", "designs", "keyed", "proof"]
STEP_MODULES = [project, patterns, designs, keyed, proof]


def _reading(tmp_path):
    """An empty Reading over tmp_path, ready for a step."""
    return Reading(root=tmp_path, folder=tmp_path / ".lekalo14", raw={},
                   pattern_sources=[], origin="project", validate=False,
                   cache=Cache(), config=Config(root=tmp_path, folder=tmp_path / ".lekalo14"),
                   errors=[])


def test_steps_are_the_filters_in_pipe_order():
    """STEPS runs project, patterns, designs, keyed, proof, in that order."""
    assert [step.__module__.rsplit(".", 1)[1] for step in STEPS] == STEP_NAMES
    assert STEPS == tuple(module.step for module in STEP_MODULES)


def test_every_file_with_a_step_stands_in_steps():
    """Every config/*.py file that defines a step is one of STEPS, and no other."""
    folder = Path(config_package.__file__).parent
    with_step = set()
    for path in sorted(folder.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if any(isinstance(node, ast.FunctionDef) and node.name == "step" for node in tree.body):
            with_step.add(path.stem)
    assert with_step == set(STEP_NAMES)
    assert {step.__module__.rsplit(".", 1)[1] for step in STEPS} == with_step


def test_every_step_gives_back_the_reading_it_was_given(tmp_path):
    """A step answers with the Reading it was given, even with nothing to read."""
    for step in STEPS:
        reading = _reading(tmp_path)
        assert step(reading) is reading
        assert isinstance(step(reading), Reading)


def test_no_step_imports_another_step():
    """A step uses base, sources, validators or bad, never another step."""
    folder = Path(config_package.__file__).parent
    for name in STEP_NAMES:
        tree = ast.parse((folder / f"{name}.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level == 1:
                assert node.module not in STEP_NAMES, name
                assert not {alias.name for alias in node.names} & set(STEP_NAMES), name
            if isinstance(node, ast.Import):
                assert not {alias.name.split(".")[0] for alias in node.names} & set(STEP_NAMES), name


def test_project_errors_set_done_and_no_config(tmp_path):
    """A project.yaml without its required fields stops the pipe with no config."""
    reading = _reading(tmp_path)
    reading.raw = {"project.yaml": YMap()}
    assert project.step(reading) is reading
    assert reading.done
    assert reading.config is None
    assert reading.errors


def test_done_stops_the_pipe(tmp_path, monkeypatch):
    """Once a step sets done, the steps after it do not run."""
    calls = []

    def first(reading):
        """Stop the pipe at once."""
        calls.append("first")
        reading.done = True
        return reading

    def second(reading):
        """Never reached when done is set."""
        calls.append("second")
        return reading

    monkeypatch.setattr(config_package, "STEPS", (first, second))
    reading = _reading(tmp_path)
    assert config_package._run_pipe(reading) is reading
    assert calls == ["first"]
    assert reading.done
