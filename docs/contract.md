# Contract — one folder, one function, three commands

> A project keeps its patterns, their links and its settings as YAML files in `.lekalo14/` and calls one function in its tests. A new entry in `patterns.yaml` is a registered pattern; there is nothing else to register.

## 1. The folder

Small files, each with one purpose. A person writes the first four, the command the last three; only the first two are needed.

| File | What it holds |
|---|---|
| `.lekalo14/project.yaml` | the format number and what is not checked |
| `.lekalo14/patterns.yaml` | the patterns |
| `.lekalo14/links.yaml` | which pattern needs which: the map of the project |
| `.lekalo14/exceptions.yaml` | allowed faults, each with a reason |
| `.lekalo14/debt.yaml` | old faults; written only by the command |
| `.lekalo14/allowed.yaml` | what a person permitted to soften, with the reason |
| `.lekalo14/read.yaml` | which version of a file its page was read against; written only by the command |

`.lekalo14/checks.py` is there only when a project has a check that YAML cannot express. When `patterns.yaml` passes about 150 lines it may be split into `patterns/<topic>.yaml`; one of the two forms, not both. Any other file is an error. Everything that can weaken a check is in this folder, so one review rule guards it all; there are no exception marks inside the checked files.

The YAML is read safely and every value as text: `no` stays "no", `1.10` stays "1.10". An unknown or repeated key, an empty value, an anchor or a tag is an error with file and line. A comment stands on a line of its own: in `text: # *` YAML takes the line for a comment and the requirement would vanish in silence, so a `#` after a value outside quotes is an error, and where quotes are missing the error says so. Wherever a list is allowed, one value may stand without the list.

## 2. The files

### 2.1 One language for paths and lines

There are no regular expressions. A path, a required line and a link are all written as the thing itself with gaps:

| Gap | Means |
|---|---|
| `{name}` | one or more of `a-z 0-9 _` in a path, also `A-Z . -` in a line; remembered under this name, and the same name again must be the same text |
| `{name?}` | the same, may be empty |
| `*` | anything inside one folder or one line |
| `**` | any folders (paths only) |

A path or a line needs fixed text besides the gaps, and two gaps never touch. A gap takes the shortest text up to what follows it. A forbidden line cannot hide in a line longer than 2000 characters: such a line is a fault where `never` is used.

### 2.2 patterns.yaml

```yaml
tool:
  type: code
  why: One module, one job; found by its name and run without opening the code
  files: tools/{topic}_/{topic}_{matter?}.py
  except: tools/*/*_test.py
  docstring:
    - "Search: *"
    - "Documentation: {page}"
  test: tools/{topic}_/{topic}_{matter?}_test.py
  doc: docs/tool/{page}.md

tool_test:
  type: test
  why: A tool is not changed without its test
  files: tools/{topic}_/{topic}_{matter?}_test.py
  tests: tools/{topic}_/{topic}_{matter?}.py

doc:
  type: page
  why: One page answers one question
  files: docs/{folder}/{name}.md
  text: "Search: *"
```

| Field | Means |
|---|---|
| `type` | what kind of thing it is; required (§ 2.2.1) |
| `why` | the reason, in a sentence; required |
| `files`, `except` | the paths of the pattern; `files` is required. A file that fits two patterns is an error |
| `text`, `docstring`, `code` | lines that must stand in the whole file, in the docstring of the module, in Python code without comments and strings. Indentation does not matter |
| `never` | the same three fields one level deeper: lines that must not stand there |
| `advice` | the same fields one level deeper: missing ones are advice, not faults |
| `empty` | `yes`: the file has no content |
| `check` | name of a function in `checks.py`: gets the file, returns `(line, expected, fix)` for every fault; its docstring is its reason and its attribute-free constant `<NAME>_BAD` is a text it must catch |

#### 2.2.1 Types: what a pattern may not forget

A type is an abstract pattern inside the package. The project writes its own pattern of that type and must fill the fields the type demands; what the type checks is checked in every pattern of it. So a project decides how its files look, but cannot leave out in silence that code needs a test.

| Type | For | Fields the project must fill | Checked in every file |
|---|---|---|---|
| `code` | modules that do something | `test`: path of its test; `doc`: path of its page; `uses`: the patterns it may import, everything else of the project is forbidden | the page names the file and is read again when the file changes (§ 2.2.2) |
| `test` | tests | `tests`: path of what it proves | a function `test_*` with a body |
| `page` | Markdown | – | one title; relative links and anchors lead somewhere |
| `config` | settings that code reads | `read_by`: the pattern that reads it | some file of that pattern names it |
| `data` | lists, samples, fixtures | `read_by`, as above | the same |
| `free` | the rest | – | the place only |

- A field that does not apply is answered, not left out: `test: none, only constants`. The answer needs a reason and is counted in `map` like an exception.
- A pattern may demand more than its type, never less.
- One level: a type has no parent. New types and new demands arrive only with a new format (§ 6).

#### 2.2.2 A change pulls the page with it

For `doc` the fingerprint of the file is kept in `.lekalo14/read.yaml`. When the file changes, the page is a fault until somebody has read it again: `lekalo14 check --read <page>` records it. For Python the fingerprint is taken from the syntax without comments and spaces, so formatting asks for nothing.

### 2.3 links.yaml

The links a type demands stand in the pattern itself; here are the others.

```yaml
service <-> unit: deploy/{name}.service
service -> setting:
  path: app/settings.py
  line: 'Setting("{key}"*'
```

`a -> b: path`: for every file of `a` the file `path` exists and belongs to `b`. `a <-> b`: also every file of `b` is needed by some `a`. The gaps are filled with the names remembered from the path and the lines of the file; a line that occurs several times gives several links. `line` must stand in the target file. A link to a pattern of the same name is allowed.

What the package knows by itself: when the target is a Markdown page, the page must name the file or its module; and in every `.md` a relative link leads to an existing file, its `#anchor` to an existing heading.

### 2.4 exceptions.yaml and debt.yaml

```yaml
tools/old_/old_import.py:
  "Search: *": removed together with the old import in March
```

A fault is named by what the pattern says: the line, the link (`tool -> doc`) or the check. `debt.yaml` lists in place of the reason what exactly is wrong: the target of the link, or a short fingerprint of the forbidden line. A count would let a new fault take the place of a repaired one. An entry that nothing needs is an error in both.

### 2.5 Patterns the package brings

They are the same in every Python project, so nobody writes them. They are kept inside the package in the same YAML and pass the same checks.

| Pattern | Files | What is checked |
|---|---|---|
| `lekalo` | `.lekalo14/*` | the files of § 1: names, fields, kinds of values, § 2.6 |
| `lekalo_test` | the test that calls `lekalo14_check` | there is one, and its result is compared with `[]` |
| `page` | no files of its own: every `.md` of any pattern | relative links and anchors lead somewhere |
| `package` | `**/__init__.py` | the place only |
| `repository` | files whose names are fixed by git, Python and pytest: `README.md`, `LICENSE`, `.gitignore`, `pyproject.toml`, `requirements*.txt`, `pytest.ini`, `conftest.py` | the place only |

A pattern of the project wins over `package` and `repository` for the same file: that is how a project asks for more. `lekalo`, `lekalo_test` and `page` cannot be replaced or switched off. The call that `lekalo_test` looks for has no `only`: a test of a part does not stand for the whole. New built-in patterns arrive only with a new format (§ 6).

### 2.6 The order: each step stands on a proven one

| Step | Checks | When it fails |
|---|---|---|
| 1 | the YAML can be read; fields, kinds and names are right; the format is known | only these errors are returned |
| 2 | the declarations agree: every name in a link exists, every gap can be filled, every line proves itself (§ 2.1), no exception without a reason | only these errors are returned |
| 3 | every file has one pattern; a link target is looked up in the list of project files, letter for letter, not on the disk | goes on: the other files can be judged |
| 4 | requirements, then links | all errors together |
| 5 | nothing is left over: dead lines, links, exceptions, debt | all errors together |

Advice, never a fault: a tighter path that fits the same files (`tools/{topic}_/{name}.py` where every file repeats its topic), a pattern with one file, a pattern of code that is `free`.

A step never works with something the step before has refused, so no error is a consequence of another one.

## 3. The test

```python
from lekalo14 import lekalo14_check

def test_lekalo14():
    assert lekalo14_check(".") == []
```

Every string of the list is one complete error:

```text
tools/db_/db_read.py:1 tool -> doc: expected the file docs/tool/db_read.md, there is none. Fix: write it or correct "Documentation: {page}" in this file.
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
| `patterns` | the YAML files themselves: blind or dead lines and links, exceptions, debt |

Without `only` all four run. A mistake that makes the answer unreliable (no patterns, a broken pattern file, unreadable files, failed git) is returned in every profile and with any `only`. There are no profiles of one's own: two words mean the same in every project.

## 5. The commands

| Command | What it does |
|---|---|
| `lekalo14 init` | reads the project and writes `.lekalo14/` and the test (§ 5.1). In a project that has it: prints proposals for files without a pattern and changes nothing |
| `lekalo14 check [--profile …] [--only …]` | the same errors; exit 1 when there are any. `--changed`: only changed files and their linked neighbours. `--base <ref>`: compare with this commit in the ratchet (§ 5.2). `--allow`: a person permits what was lost. `--pay`: removes paid debt from the record |
| `lekalo14 map [path]` | patterns, number of files, links; for a path: its pattern and its neighbours |

### 5.1 What init finds out by itself

Nobody writes these files from nothing. `init` proposes, the project corrects.

1. **Patterns**: files whose paths differ only in places become one path with gaps; a folder name repeated in the file name becomes the same gap.
2. **Lines**: a beginning that stands in the files of a pattern (`Search: `, `# … — …`, `def test_`) becomes a required line.
3. **Links**: a path that can be filled from the names of a file and exists becomes a link, in both directions when it holds in both.
4. **Threshold**: a proposal needs at least 3 files and must hold for at least 9 of 10; the count is written beside it as a comment (`# 61 of 66`). The rest becomes debt, so the test is green at once and the list of old faults is ready.
5. **Reasons**: a program cannot know why. `why` is written as `TODO` (a bare `?` is not readable YAML), an unknown link as `none, TODO`: advice in `soft`, a fault in `strict`, until a person or an agent answers.

The same project gives the same files, byte for byte. What `init` writes passes steps 1 to 5 before it is written; otherwise nothing is written.

### 5.2 The ratchet: a description moves only towards stricter

A red test can be made green in two ways: repair the code or soften the rule. The second needs a person.

Every pair of a file and a requirement is one check: a line, a forbidden line, a link, a field of the type, the ownership of the file itself. The package takes the files as they are now and lists the checks twice: by the description before the change and by the description after it.

| Compared | Meaning |
|---|---|
| a check of the old list is missing in the new one | the rule was softened: an error that names the file and the requirement |
| a check became advice, an exception or debt; a file became `free` or ignored | the same |
| new checks | stricter: welcome |
| a file was deleted | its checks are gone from both lists: nothing to say |

- The lists are compared, not their lengths: ten new easy checks do not pay for one that disappeared.
- The package need not know whether `*` is softer than `Search: *`: the old check is no longer there, and that is enough. A requirement that was reworded and not softened is asked about as well; one question too many is better than one too few.
- "Before" is the description on the main branch, because that is where a softened rule would do harm. In this order: `--base <ref>`; the default branch of the remote (`origin/HEAD`, else `origin/main`, `origin/master`); the local `main` or `master` when the work is on another branch; without all of these the commit before the last change of `.lekalo14/`. Never the upstream of a working branch and never its own last commit: a rule softened and committed would be compared with itself.
- Three answers are not the same and are never mixed up: the main branch has no `.lekalo14/` yet (the project joins now: nothing to compare, no error); its description cannot be read (an error with the reason); there is no git history (advice in `soft`, an error in `strict`).
- Permission: `lekalo14 check --allow "<reason>"` shows the lost checks and asks a person at the terminal; the answer is written to `.lekalo14/allowed.yaml`: the lost checks and the reason. An entry fits only these checks. Without a terminal the command writes nothing and says that a person has to run it.
- A program cannot tell a person from an agent that types for one. So `allowed.yaml` is the one file to put under a required review (`CODEOWNERS`): then the last word is outside the reach of whoever wrote the code.

The answer shows the volume: `checks: 1240 before, 1236 now: 4 lost, 0 added`.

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
5. **What is promised:** the file names and fields of § 1 and § 2, the arguments and the answer of a `check` function, `lekalo14_check(root, profile, only)`, the commands and exit codes. New arguments get defaults. The wording of an error is not promised.
6. **Proof.** `tests/formats/<N>/` holds a small frozen project of every format with its expected errors (file, line, name of the fault). A released folder is never edited; every version of the package must pass all of them.

Format 1 is frozen with package 1.0.0. Until then (0.x) it may still change after trials on real projects.
