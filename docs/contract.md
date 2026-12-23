# Contract — the declarations and the functions

> A project declares patterns as plain Python data and calls one function in its tests.

## 1. The test

```python
from lekalo14 import lekalo14_check

def test_lekalo14():
    assert lekalo14_check(".") == []
```

`lekalo14_check(root) -> list[str]`: every string is one complete error:

```text
billing/service.py:12 service -> setting: expected a setting "billing.port", found none. Fix: declare it in settings.py or correct the name.
```

## 2. The declarations (frozen dataclasses)

| Type | Fields |
|---|---|
| `Pattern` | `name`, `why`, `files` (globs from the root), `rules`, `keys` (function: file -> `Key`s it offers), `links`, `template` (text for a new file) |
| `Rule` | `name`, `why`, `check` (function: file -> `Finding`s), `good`, `bad` (samples) |
| `Link` | `to` (pattern name), `why`, `refs` (function: file -> `Key`s it needs), `required` (every key of the target must be referenced) |
| `Key` | `value`, `line` |
| `Finding` | `line`, `expected`, `found`, `fix` |
| `File` | `path` (from the root, posix), `text`, `tree` (parsed Python syntax, lazily, `None` for other files) |

A check receives a `File` and touches nothing else: no disk, no import of the checked code.

## 3. Where a project declares them

```toml
[tool.lekalo14]
patterns = ["myproject.patterns:PATTERNS"]   # several sources are joined; one name twice is an error
debt = "lekalo14_debt.json"

[[tool.lekalo14.ignore]]
files = "vendor/**"
why = "third-party code, replaced as a whole"
```

The files are those git tracks plus new files it does not ignore. An `ignore` without `why`, or matching nothing, is an error.

## 4. The commands

| Command | Answer |
|---|---|
| `lekalo14 check [root]` | the same errors as the function; exit 1 when there are any |
| `lekalo14 map [root]` | patterns with their files, and the links between them |
| `lekalo14 affected <file>…` | files to check again: linked patterns in both directions |
| `lekalo14 new <pattern> <path>` | a file from the template; never overwrites |
| `lekalo14 docs [--check]` | one page per pattern, generated from its declaration |
| `lekalo14 debt` | records today's findings the first time; afterwards only removes paid ones |

An exception in a file: `# lekalo14: allow <rule> — <reason>` on the line or the line above.
