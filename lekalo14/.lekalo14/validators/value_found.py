"""The built-in value_found validator: a value stands somewhere as another line."""

from lekalo14.gaps import gaps_line

BAD = [
    ({"line": "Version: *", "in": "app/**/*.py", "as": 'version = "{value}"'},
     {"a.py": '"""Version: 1.2.3\n"""\n', "app/b.py": 'version = "9.9.9"\n'}),
    ({"line": "Version: *", "in": "docs/**/*.md", "as": 'version = "{value}"'},
     "Version: 1.0\n"),
]


def value_found(file, line, **settings):
    """Every value found on `line` stands in a file of `in` as the line `as`."""
    in_pattern = settings["in"]
    as_line = settings["as"]
    if line.count("*") != 1:
        return f"a line with one *: {line!r}"
    candidates = file.files(in_pattern)
    errors = []
    for value in file.find(line):
        wanted = as_line.replace("{value}", value)
        if not any(_has_line(file, rel, wanted) for rel in candidates):
            errors.append(f"the value {value!r} stands in no file of {in_pattern} "
                          f"as {wanted}: add it or correct the value")
    return "\n".join(errors) if errors else True


def _has_line(file, rel, wanted):
    """Whether one project file holds the wanted line, as text or as a pattern."""
    try:
        view = file.open(rel)
    except Exception:  # noqa: BLE001
        return False
    if "*" in wanted:
        try:
            gap = gaps_line(wanted)
        except Exception:  # noqa: BLE001
            return False
        return any(gap.match(line.strip()) is not None
                   for line in view.anywhere.splitlines())
    return any(line.strip() == wanted.strip() for line in view.anywhere.splitlines())
