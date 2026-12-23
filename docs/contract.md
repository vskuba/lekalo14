# Contract — one folder, one function, three commands

> A project keeps its patterns, their links and its settings as YAML files in `.lekalo14/` and calls one function in its tests. A new file in `patterns/` is a registered pattern; there is nothing else to register.

## 1. The folder

| File | What it holds | Needed |
|---|---|---|
| `.lekalo14/project.yaml` | the format number and the files that are not checked, each with a reason | yes |
| `.lekalo14/patterns/<name>.yaml` | one pattern: why, files, rules, samples | at least one |
| `.lekalo14/links.yaml` | all links between patterns: the map of the project in one file | no |
| `.lekalo14/exceptions.yaml` | allowed faults, each with a reason | no |
| `.lekalo14/debt.yaml` | faults that were there when the project joined; written only by the command | no |
| `.lekalo14/checks/<pattern>.py` | checks that a search cannot express | no |

Any other file in the folder is an error. Everything that can weaken a check is here, so one review rule guards it all; there are no exception marks inside the checked files.

The YAML is read safely and every value as text: `no` stays "no", `1.10` stays "1.10"; each field then converts its own kind. An unknown key, a repeated key, an anchor or a tag is an error with file and line.

## 2. The files

### 2.1 project.yaml

```yaml
format: 1
ignore:
  - files: vendor/**
    why: third-party code, replaced as a whole
```

### 2.2 patterns/tool.yaml

```yaml
name: tool
why: One module, one job; a reader finds it by its name and runs it without opening the code.
files: tools/{topic}_/{topic}_{matter?}.py
except: tools/*/*_test.py
doc:
  find: '^Documentation: (?P<page>\w+)$'
  path: docs/tool/{page}.md
rules:
  - name: search_line
    in: docstring
    find: '^Search: \S'
    why: the search finds a tool by the words of a person who does not know its name
    good: |
      """Read a table.

      Search: read rows of a table."""
    bad: |
      """Read a table."""
```

- `name` equals the file name. `files` and `except`: one path or a list. `{name}` is one or more of `a-z 0-9 _`, `{name?}` may be empty; the same name twice must be the same text. `*` is anything inside one folder, `**` any folders. Two patterns that match one file are an error, solved with `except`.
- A rule has exactly one of `find` (must be present), `never` (must be absent), `check` (a function of `checks/<pattern>.py`: it gets the file and returns `(line, expected, fix)` for each fault). `^` and `$` are the ends of a line. `in`: `text` (default), `docstring` or `code` (Python without comments and strings). `advice: yes` makes the rule soft. `good` and `bad` are required, one text or a list.
- `doc`: the page of the file; `find` is optional when the path follows from `files`.

### 2.3 links.yaml

```yaml
- from: tool
  to: tool_test
  path: tools/{topic}_/{topic}_{matter?}_test.py
  why: a tool without a test breaks unnoticed
- from: service
  find: 'port=setting\("(?P<key>[\w.]+)"\)'
  to: setting
  path: app/settings.py
  text: 'Setting("{key}"'
  back: yes
  why: a port that no setting declares cannot be changed
```

`path` is a file of the pattern `to`, filled from the names in `files` and in the optional `find` (every match is one link). `text` must stand in that file. `back: yes`: every file of `to` must be linked by someone.

| Link | Who declares it |
|---|---|
| file -> its documentation page | the package knows it; the pattern gives `doc`. The page must exist and name the file or its module; several files may share a page |
| page -> page, page -> file | the package, always on: a relative link in any `.md` leads to an existing file, its `#anchor` to an existing heading |
| any other pair | the project, in `links.yaml` |

### 2.4 exceptions.yaml and debt.yaml

```yaml
- file: tools/old_/old_import.py
  rule: tool.search_line
  why: removed together with the old import in March
```

`debt.yaml` holds `file`, `rule`, `count`. An entry that nothing needs is an error in both.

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
| `patterns` | the pattern files themselves: samples, dead rules, exceptions, debt |

Without `only` all four run. A mistake that makes the answer unreliable (no patterns, a broken pattern file, unreadable files, failed git) is returned in every profile and with any `only`. There are no profiles of one's own: two words mean the same in every project.

## 5. The commands

| Command | What it does |
|---|---|
| `lekalo14 init` | creates `.lekalo14/`, a first pattern and the test; in a project that has patterns records today's findings as debt, once |
| `lekalo14 check [--profile …] [--only …]` | the same errors; exit 1 when there are any. `--changed`: only changed files and their linked neighbours. `--base <ref>`: also names every weakening since that commit. `--pay`: removes paid debt from the record |
| `lekalo14 map [path]` | patterns, number of files, links; for a path: its pattern and its neighbours |

## 6. Versions: an update never breaks a project

Two numbers, two meanings:

| Number | What it says |
|---|---|
| `format` in `project.yaml` (1, 2, 3…) | by which contract these files are written and judged |
| version of the package | which code runs; every version reads every format from 1 to its own newest |

1. **Same format, same answer.** For files of one format a newer package gives the same errors. A stricter or new check, a changed meaning and a repaired check that would find more all arrive with the next `format`; until then they are printed as advice "from format N".
2. **The project decides when to move**: `lekalo14 init --upgrade` shows what changes and what new findings appear, then rewrites the files. Nothing moves by itself.
3. **A newer format than the package knows is one clear error**: which format is needed and that the package must be updated. It is never read by guess.
4. **An old format is lifted in memory** step by step, 1 -> 2 -> 3, by one small function per step; the rest of the code knows only the newest format.
5. **What is promised:** the file names and fields of § 1 and § 2, the arguments of a `check` function, `lekalo14_check(root, profile, only)`, the commands and exit codes. New arguments get defaults. The wording of an error is not promised.
6. **Proof.** `tests/formats/<N>/` holds a small frozen project of every format with its expected errors (file, line, rule). A released folder is never edited; every version of the package must pass all of them.

Format 1 is frozen with package 1.0.0. Until then (0.x) it may still change after trials on real projects.
