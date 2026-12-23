# Contract — one folder, one function, three commands

> A project keeps its patterns as pages in `lekalo/` and calls one function in its tests. A new page in the folder is a registered pattern; there is nothing else to register.

## 1. The folder

| File | What it is |
|---|---|
| `lekalo/<pattern>.md` | one pattern: explanation, declaration, samples |
| `lekalo/<pattern>.py` | optional: rules that a search cannot express |
| `lekalo/lekalo.toml` | optional: ignored files and exceptions, each with a reason |
| `lekalo/debt.json` | written by the command: findings that were there when the project joined |

Everything that can weaken a check is in this folder, so one review rule guards it all. There are no exception marks inside the checked files.

## 2. A pattern

````markdown
# tool — one command for an agent

> One module, one job: a reader finds it by its name and runs it without opening the code.

```toml lekalo
files = "tools/{topic}_/{topic}_{matter}.py"
doc = '^Documentation: (?P<page>\w+)$ -> docs/tool/{page}.md'

[[rule]]
name = "says_what_it_does"
in = "docstring"
find = '^[A-Z].*\.$'
why = "the first line is what a search shows"

[[link]]
to = "tool_test"
path = "tools/{topic}_/{topic}_{matter}_test.py"
why = "a tool without a test breaks unnoticed"
```

```python good
"""Read a table.

Documentation: db_read
"""
```

```python bad says_what_it_does
"""reads"""
```
````

- `files`: one path or a list. `{name}` is one or more of `a-z 0-9 _`; the same name twice must be the same text. `*` is anything inside one folder, `**` any folders. When two patterns match, the one with more fixed text does not win: it is an error, solved with `except = "…"`.
- `[[rule]]`: `find` must be present; `never` must be absent; `check = "function"` calls that function of `lekalo/<pattern>.py`, which gets the file and returns `(line, expected, fix)` for each fault. `in` is `text` (default), `docstring` or `code` (Python without comments and strings). `soft = true` makes it advice.
- `[[link]]`: `path` is a file of the pattern `to`, filled from the names in `files` and in the optional `find` (`(?P<key>…)`, every match is one link). Optional `text` must stand in that file. `back = true`: every file of `to` must be linked by someone.
- `doc`: the page of the file (§ 2.1).
- Samples: one `good` for the pattern, one `bad <rule>` for every rule.

### 2.1 Links the package knows and links of the project

| Link | Who declares it |
|---|---|
| file -> its documentation page | the package knows it; the pattern gives one line `doc`: a path (`docs/tool/{topic}_{matter}.md`), or a search in the file and the path made from it. The page must exist and must name the file or its module; several files may share a page |
| page -> page, page -> file | the package, always on: in every `.md` of the project a relative link leads to an existing file, and its `#anchor` to an existing heading |
| any other pair: tool -> test, service -> setting | the project, with `[[link]]`: only the project knows what belongs together |

## 3. The test

```python
from lekalo14 import lekalo14_check

def test_lekalo14():
    assert lekalo14_check(".") == []
```

Every string of the list is one complete error:

```text
tools/db_/db_read.py:1 tool.doc: expected the page docs/tool/db_read.md, there is no such file. Fix: write the page or correct the "Documentation:" line.
```

## 4. Profiles and kinds of checks

`lekalo14_check(root, profile="soft", only=None)`

| Profile | Fails on | For |
|---|---|---|
| `soft` | every new fault of a hard rule; old debt is forgiven, advice is printed as a warning | everyday tests, joining a project |
| `strict` | everything: debt and advice too | release, CI of a finished project |

| `only` | What it checks |
|---|---|
| `files` | every file has exactly one pattern |
| `structure` | the rules |
| `links` | the links, both ends |
| `patterns` | the pages themselves: samples, dead rules, exceptions, debt |

Without `only` all four run. A mistake that makes the answer unreliable (no patterns, a broken page, unreadable files, failed git) is returned in every profile and with any `only`. There are no profiles of one's own: two words mean the same in every project.

## 5. The commands

| Command | What it does |
|---|---|
| `lekalo14 init` | creates `lekalo/`, a first pattern and the test; in a project that has patterns records today's findings as debt, once |
| `lekalo14 check [--profile …] [--only …]` | the same errors; exit 1 when there are any. `--changed`: only changed files and their linked neighbours. `--base <ref>`: also names every weakening since that commit. `--pay`: removes paid debt from the record |
| `lekalo14 map [path]` | patterns, number of files, links; for a path: its pattern and its neighbours |
