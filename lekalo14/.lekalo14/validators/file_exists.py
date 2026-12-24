"""The built-in file_exists validator: a named file, or one per found value."""

BAD = [
    ({"path": "docs/missing.md"}, "# Doc\n"),
    ({"line": "Documentation: *", "path": "docs/*/{value}.md"},
     {"doc.py": '"""Documentation: gone\n"""\n'}),
    ({"line": "Documentation: *", "path": "docs/*/{value}.md"},
     {"b.py": '"""Documentation: gone\n"""\n', "a.py": '"""Documentation: here\n"""\n',
      "docs/x/here.md": "# Here\n"}),
]


def file_exists(file, path, line=None):
    """The file at `path` is there; with `line`, one per value found on such lines."""
    if line is None:
        errors = _check(file, path, None)
        return errors[0] if errors else True
    if line.count("*") != 1:
        return f"a line with one *: {line!r}"
    errors = []
    for value in file.find(line):
        errors.extend(_check(file, path.replace("{value}", value), value))
    return "\n".join(errors) if errors else True


def _check(file, path, value):
    """One missing path as an error line, or nothing when some file fits it."""
    try:
        found = file.files(path)
    except Exception as exc:  # noqa: BLE001
        return [f"a path {path!r} the project knows, found {type(exc).__name__}: {exc}"]
    if found:
        return []
    if value is None:
        return [f"there is no {path}: create it"]
    return [f"the value {value} is named here, but {path} is not there: "
            "create it or correct the name"]
