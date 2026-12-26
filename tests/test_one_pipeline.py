"""One pipeline: every entry point presents the order of one function."""
import ast
import inspect
import textwrap


def _names_of(function) -> set[str]:
    """Every name a function mentions in its own source."""
    tree = ast.parse(textwrap.dedent(inspect.getsource(function)))
    return {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}


def test_one_function_owns_the_check_order():
    """The command, lekalo14_check and lekalo14_report present check_outcome."""
    from lekalo14 import report
    from lekalo14.commands.check import Check

    assert hasattr(report, "check_outcome")
    for function in (Check.run, report.lekalo14_report, report._child_main):
        names = _names_of(function)
        assert "check_outcome" in names, function.__name__
        assert "ratchet_result" not in names, function.__name__
        assert "list_files" not in names, function.__name__
