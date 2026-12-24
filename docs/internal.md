# Built-in validators — the three validators that ship inside the package

> Three validators live in the package's own `.lekalo14/validators/`, and a pattern asks
> them by the `internal.` prefix. Settings are handed to the function by name, and the
> ratchet compares them name by name like lines.

Search: internal.file_exists, internal.value_found, internal.value_unique, settings of a validator, a file that is there, a value that stands somewhere, a value that is unique

Three validators ship inside the package, in its own `.lekalo14/validators/`.
Nothing is fetched. A name after `internal.` is one of them; without the prefix,
a validator is the project's own file in `.lekalo14/validators/`. An unknown name
after `internal.` is an error listing the available ones.

```yaml
tool:
  description: One command of the app
  files: "app/{name}.py"
  validators:
    - internal.file_exists: {line: "Documentation: *", path: "docs/*/{value}.md"}
    - internal.file_exists: {path: "app/{name}_test.py"}
    - short_lines
```

Settings are a mapping of names to texts, handed to the function by name:

```python
def file_exists(file, path, line=None):
    ...
```

A missing, unknown or empty setting is an error at its YAML line, found before
any file is read. `{value}` in a setting is the text standing in place of `*` on
the line; `{name}` and other gaps are the gaps of the pattern's `files`, bound
per file. A gap the pattern does not remember is an error. One pattern may ask
one validator several times with different settings. The ratchet compares a
validator and its settings name by name, like lines: a changed or gone setting
is a loss.

A line that is not found gives no error here: whether the line must be there is
said by `contain`, not by a validator. The pair is this:

```yaml
tool:
  description: One command of the app
  files: "app/{name}.py"
  comment:
    contain: "Documentation: *"
  validators:
    - internal.file_exists: {line: "Documentation: *", path: "docs/*/{value}.md"}
```

The `contain` says the line stands in the file; the validator says the file it
names is there.

## 1. `internal.file_exists`

Settings: `path`, and `line` optional. An error when the file is not there; with
`line`, one error per value found on such lines, where `{value}` in `path` is
the found value. `path` may hold `*` and `**`.

Good file — the page it names is there:

```python
"""Documentation: tool"""
```

```yaml
tool:
  description: One command of the app
  files: "app/{name}.py"
  validators:
    - internal.file_exists: {line: "Documentation: *", path: "docs/*/{value}.md"}
```

Bad file — the page is gone:

```python
"""Documentation: tool"""
```

Printed error:

```text
app/tool.py:1  the value tool is named here, but docs/*/tool.md is not there: create it or correct the name
```

Without `line` the path is checked as written (with `{name}` bound per file):

```yaml
tool:
  description: One command of the app
  files: "app/{name}.py"
  validators:
    - internal.file_exists: {path: "app/{name}_test.py"}
```

Bad file — no test beside the tool:

```text
app/tool.py:1  there is no app/tool_test.py: create it
```

## 2. `internal.value_found`

Settings: `line`, `in`, `as`. An error when a value found on `line` stands in no
file of `in` as the line `as`, where `{value}` in `as` is the found value.

Good file — the value stands as `version = "1.0.0"` in a file of `app/`:

```python
"""Version: 1.0.0"""
version = "1.0.0"
```

```yaml
tool:
  description: One command of the app
  files: "app/{name}.py"
  validators:
    - internal.value_found: {line: "Version: *", in: "app/**/*.py", as: 'version = "{value}"'}
```

Bad file — the value is in no file of `app/` as that line:

```python
"""Version: 1.0.0"""
```

Printed error:

```text
app/tool.py:1  the value '1.0.0' stands in no file of app/**/*.py as version = "1.0.0": add it or correct the value
```

## 3. `internal.value_unique`

Settings: `line`, `in`. An error when the same value stands on such a line of
another file of `in`, or twice in this one; the error names the other place.

Good file — the value is on such a line only here:

```python
"""Version: 1.0.0"""
```

```yaml
tool:
  description: One command of the app
  files: "app/{name}.py"
  validators:
    - internal.value_unique: {line: "Version: *", in: "app/**/*.py"}
```

Bad file — the same value on such a line of another file:

```python
"""Version: 1.0.0"""
```

Printed error:

```text
app/tool.py:1  the value '1.0.0' stands also in app/other.py on line 1: remove it from one of the files
```

Twice in one file names both lines:

```text
app/tool.py:1  the value '1.0.0' stands twice in this file, on line 1 and line 2: remove one
```

`file.line` is the number of the first raw line holding the text, or an error
when none does; with a `*` the text is read like a pattern line. `file.path`
is root-relative, `file.root` is the root. The whole `file` object is one
table in the contract, with an example per row.
