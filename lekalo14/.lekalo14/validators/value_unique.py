"""The built-in value_unique validator: a value is on such a line only once."""

from lekalo14.view import ViewError

BAD = [
    ({"line": "Version: *", "in": "app/**/*.py"},
     '"""Version: 1.0\nVersion: 1.0\n"""\n'),
    ({"line": "Version: *", "in": "app/**/*.py"},
     {"a.py": '"""Version: 2.0\n"""\n', "app/b.py": '"""Version: 2.0\n"""\n'}),
]


def value_unique(file, line, **settings):
    """A value on `line` is in this file once and in no other file of `in`."""
    in_pattern = settings["in"]
    if line.count("*") != 1:
        return f"a line with one *: {line!r}"
    errors = []
    for value in file.find(line):
        errors.extend(_twice(file, line, value))
        errors.extend(_elsewhere(file, line, value, in_pattern))
    return "\n".join(errors) if errors else True


def _twice(file, line, value):
    """The value twice in this one file, naming both places."""
    needle = line.replace("*", value, 1)
    places = [number for number, raw in enumerate(file.anywhere.splitlines(), 1)
              if needle in raw]
    if len(places) < 2:
        return []
    return [f"the value {value!r} stands twice in this file, on line {places[0]} "
            f"and line {places[1]}: remove one"]


def _elsewhere(file, line, value, in_pattern):
    """The value on such a line of another file of `in`, naming the other place."""
    needle = line.replace("*", value, 1)
    errors = []
    for rel in file.files(in_pattern):
        if rel == file.path.as_posix():
            continue
        try:
            other = file.open(rel)
            if value not in other.find(line):
                continue
            try:
                number = other.line(needle)
            except ViewError:
                number = 1
            errors.append(f"the value {value!r} stands also in {rel} on line {number}: "
                          "remove it from one of the files")
        except Exception:  # noqa: BLE001
            continue
    return errors
