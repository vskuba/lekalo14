# Contract — one file, many patterns, four places

> A project keeps its patterns, the exceptions to them and its settings as YAML files in
> `.lekalo14/`, its validators and helpers as small Python functions in
> `.lekalo14/validators/` and `.lekalo14/helpers/`. One command checks every file. A pattern
> describes one entity of the project: its key is the name of the entity (`tool`, `page`,
> `test`), `description` is the entity which this pattern describes, and the rest says how
> its files look. The description never becomes softer without a person's consent.

## 1. The folder

Small files, each with one purpose. A person writes the patterns, the exceptions and the
validators and helpers; the command writes the debt.

| File | What it holds |
|---|---|
| `.lekalo14/project.yaml` | the format number, the profile, the validator timeout and the ignored paths |
| `.lekalo14/project_local.yaml` | what one machine changes in `project.yaml`, see 1.2; written by `init` and by the map, git does not see it |
| `.lekalo14/patterns.yaml` | the patterns, and/or the `import` list; `import` may stand anywhere, examples put it at the top |
| `.lekalo14/<path>.yaml` | patterns imported by `patterns.yaml` from anywhere inside `.lekalo14/`, or the old split form `patterns/<topic>.yaml` when there is no `patterns.yaml` |
| `.lekalo14/design_patterns.yaml` | the design patterns: which patterns stand together, see 2.5; may have an `import` list too |
| `.lekalo14/exceptions.yaml` | allowed errors, each with a reason |
| `.lekalo14/debt.yaml` | old errors; written only by the command |
| `.lekalo14/map.html` and `.lekalo14/.gitignore` | the page of `lekalo14 map --html` and the file that keeps them and `project_local.yaml` out of git; written only by the commands |
| `.lekalo14/validators/<name>.py` or `.lekalo14/validators/<folder>/<name>.py` | one validator: one function, its docstring and its `BAD` text or list of texts; its name is the path from `validators/` without `.py` |
| `.lekalo14/helpers/<name>.py` or `.lekalo14/helpers/<folder>/<name>.py` | one helper: one function of that name, its docstring and no `BAD`; its name is the path from `helpers/` without `.py` |
| `lekalo14/.lekalo14/` (inside the package) | the system folder: the same shape as a project folder — `project.yaml`, `patterns.yaml`, `validators/`, `helpers/` — shipped with the package and read by the same code |

`patterns.yaml` may be split with `import` into YAML files anywhere inside `.lekalo14/`
when it passes about 150 lines; one of the two forms, not both. Any other file is an error. The system folder inside the
package is the same shape, and it is read by the same code: first the system configuration
is checked against the project's `.lekalo14/`, before any project file or git history is
touched, then the project's patterns run.

`project.yaml` holds only `format`, `profile`, `timeout` and `ignore`. `timeout` is how
long one validator child may run, in seconds: 60 by default. `ignore` lists the paths
neither the check nor the analyzer reads, each with a reason. What git hides is not read either way:

```yaml
ignore:
  - files: "vendor/**"
    description: third-party code, checked by its own tests
```

System patterns run first and every matching
pattern is judged; a project `ignore` or `except` never takes a system error away. A symbolic link anywhere in
`.lekalo14/` is an error, both in the present tree and in the base description. There is no `checks.py`,
no `links.yaml`, no `read.yaml` and no `allowed.yaml`; the package does not check links
between files, track which page was read against which file, or keep permissions in a
file of the project.

### 1.1 Imports

`import` lists one or more paths of pattern files. It may stand anywhere in `patterns.yaml`; examples put it at the top:

```yaml
import:
  - payment/patterns.yaml
  - mail/patterns.yaml
```

A path is counted from `.lekalo14/`, ends in `.yaml`, uses `/`, and stays inside `.lekalo14/`:
no absolute path, no `..`, no gap or `*`, no address, no symbolic link on the way. It may
not name `patterns.yaml`, `project.yaml`, `project_local.yaml`, `exceptions.yaml`, `debt.yaml`, or a file in
`validators/` or `helpers/`. Each imported file holds patterns in the same form, may not
import itself, and holds at least one pattern. A missing file, a file imported twice, or a pattern named `import` is an error with the
file and line. An imported file is read only when an `import` names it; every other YAML file in
`.lekalo14/` is an error, `nobody reads it; import it or remove it`. One pattern name may
stand in only one file; a duplicate error names both files and their lines. The reader
sorts imports, so the order of messages does not depend on the order of the list.
`patterns.yaml` may hold only the `import` list. When there is no `patterns.yaml`, the old
split form `patterns/<topic>.yaml` is still read as before. A pattern that moves between
files unchanged loses nothing; removing an `import` loses every rule of its file. The
reader returns each pattern with its real file and line, so errors, `map`, `--profile`,
lost rules and BEFORE/AFTER all name the imported file.

The YAML is read safely and every value as text: `no` stays "no", `1.10` stays "1.10". An
unknown or repeated key, an empty value, an anchor, a tag or a second description after `---` is an error with file and line.
A `#` after a space starts a comment, and a requirement could vanish in it in silence. So in
`contain: # *`, and after a value without quotes on the line of its key, a `#` is an error,
and the error shows the line with quotes. After a value in quotes, a closed `[list]` or an item
of a list a comment may stand: in `- app/*.py  # tools` the value is `app/*.py`. Wherever a list is allowed, one
value may stand without the list.

### 1.2 The settings of one machine

`project.yaml` lies in git and is the same for everybody. Beside it `project_local.yaml` holds what one machine
changes in it. `init` writes the file and hides it from git; in a fresh clone run `lekalo14 init` again, it adds
only this file. lekalo14 looks for it first; when it is not there, `project.yaml` works alone.

```yaml
import: project.yaml
ignore:
  - files: "docs/old/**"
    description: chosen on the map
```

`import: project.yaml` is required. `ignore` and `timeout` may follow, and each goes instead of the same field of
`project.yaml`; a field that is not there keeps its value from `project.yaml`. So `ignore: []` reads everything.

This `ignore` is only for the map and the analyzer. The check and the ratchet follow the `ignore` of
`project.yaml`: a list the others do not see must not make the check weaker, and so it needs no consent. For the
same reason `profile` is refused here; `lekalo14 check --profile strict` is stricter for one run.

## 2. Patterns

```yaml
tool:
  description: A tool module
  files: "app/{topic}_/{name}.py"
  except: "app/*/*_test.py"

  comment:                          # what is written for people
    contain: ["Search: *", "Documentation: *"]
    not_contain: "TODO*"
  code:                             # what the program does
    contain: "def {name}(*"
    not_contain: ["print(*", "import requests"]
  text:                             # plain text
    not_contain: "*http://*"
  anywhere:                         # the file as it is, line by line
    not_contain: "*password=*"

  validators: file_exists
```

| Field | Means |
|---|---|
| `description` | the entity which this pattern describes; required |
| `files`, `except` | the paths of the pattern; `files` is required. Every pattern that names a file judges it, system first; demands only add up |
| `comment` | every comment of the file, not only the first; in Python also module, class and function docstrings |
| `code` | the program without comments and without the words inside quotes; quotes stay, empty |
| `text` | the words inside quotes; in a file without code everything that is not a comment |
| `anywhere` | the file as it is, line by line; nothing is taken apart |
| `validators` | names of validators in `.lekalo14/validators/<name>.py`, or in a subfolder as `folder/<name>`; every name is asked about every file of the pattern |

The place comes first, then `contain` and `not_contain` under it. A field takes one text
or a list. Required: `description` and `files`. Every pattern is judged with its own
captures of `{name}`; an error names its pattern when more than one asks. Contradictory demands are exact: a
`contain` and a `not_contain` with the same place and the same words are one error of the
two patterns, not of the file, and exceptions and debt cannot silence it. Everything
lekalo14 reads lies in the project and in the installed package: the linter cannot judge
an external resource, so it uses none. Two projects that want the same pattern copy it.

The four places do not overlap. A character belongs to one of `comment`, `code` and
`text`, or to none: comment marks, `<?php`, `#!` and Python docstring delimiters belong to
none. Quote marks of ordinary strings belong to `code`, while the words between them
belong to `text`; a Python docstring's words belong to `comment`. `anywhere` is not their sum: it sees a mixed line such as
`API = "http://x"  # test`, it sees the marks and it works for every language, including
one the package does not know.

The marks of a comment are taken off before a line is compared: `"""`, `/**`, a leading
`*`, `#`, `//`, `--` and `<!--`. So `Search: *` is written the same for every language.
A file that cannot be taken apart — an open quote, or Python that does not parse — is one
error at its line, while `anywhere` still works on the file. A file is taken apart only when a
line's answer depends on it: when the fixed part of the line is nowhere in the file, the answer
is known without taking it apart, and a "cannot be taken apart" error appears only when the
answer needs the places.

### 2.1 System patterns

The package ships its own patterns in `lekalo14/.lekalo14/patterns.yaml`, read by the same
reader as a project: `lekalo` (the `.lekalo14/**/*.yaml` files), `lekalo_map` (the
`.lekalo14/map.html` page and its `.gitignore`), `lekalo_test`, `package`, `repository`,
`validator` and `helper`. They are gathered into one pattern list ahead of
the project's patterns, and every matching pattern is judged, system first. A project
pattern adds its demands to a system pattern; it never takes one away. The `validator` and
`helper` patterns are the naming rules: a validator is
`.lekalo14/validators/{folders}/{subject}_{check}.py` with `BAD = *` and
`def {subject}_{check}(file):`, never `print(*`; the folders are optional, and the
function is always the last part of the name. A helper is
`.lekalo14/helpers/{folders}/{subject}_{what}.py` with `def {subject}_{what}(*`,
never `print(*`. A validator or helper written in any other shape
is an error of the system pattern, not of the project.

### 2.2 Languages

One table by extension, and by `#!` when the file has no extension, drives one small
scanner. Python uses `tokenize` and `ast`.

| Language | Files | Places |
|---|---|---|
| Python | `.py`, `python` in `#!` | `comment`, `code`, `text`, `anywhere` |
| PHP | `.php`, `php` in `#!` | `comment`, `code`, `text`, `anywhere` |
| JavaScript, TypeScript | `.js`, `.mjs`, `.cjs`, `.jsx`, `.ts`, `.mts`, `.cts`, `.tsx`, `node` in `#!` | `comment`, `code`, `text`, `anywhere` |
| CSS | `.css` | `comment`, `code`, `text`, `anywhere` |
| shell | `.sh`, `.bash`, `.zsh`, `sh`/`bash`/`zsh` in `#!` | `comment`, `code`, `text`, `anywhere` |
| SQL | `.sql` | `comment`, `code`, `text`, `anywhere` |
| YAML, TOML, ini, `.env`, systemd units, Dockerfile | `.yaml`, `.yml`, `.toml`, `.ini`, `.cfg`, `.conf`, `.env`, `.service`, `.socket`, `.timer`, `.target`, `.mount`, `.path`, `.slice`, `.scope`, `.device`, `.swap`, `.automount`, `Dockerfile`, `*.dockerfile` | `comment`, `text`, `anywhere` |
| Markdown, HTML | `.md`, `.markdown`, `.html`, `.htm` | `comment`, `text`, `anywhere` |
| JSON | `.json` | `text`, `anywhere`; the whole file is text |
| unknown | anything else | `text`, `anywhere`; the whole file is text |

`code` asked of a file without code is an error of the pattern that names `text` in its
place. PHP outside `<?php ... ?>` is text. A here-document is text. `//` inside quotes is
not a comment, and a quote inside a comment opens nothing; the sample projects prove both
for every language.

### 2.3 One language for paths and lines

There are no regular expressions. A path, a required line and a forbidden line are all
written as the thing itself with gaps:

| Gap | Means |
|---|---|
| `{name}` | one or more of `A-Z a-z 0-9 _ -` in a path; one or more of `A-Z a-z 0-9 _ . -` in a line; remembered under this name, and the same name again must be the same text |
| `{name?}` | the same, may be empty |
| `*` | anything inside one folder or one line |
| `**` | any folders (paths only) |

The name of the gap itself is in small letters. A path or a line needs fixed text besides
the gaps, and two gaps never touch. A gap takes the shortest text up to what follows it. A
line is judged like any other, however long: the match is linear in its length. Paths are
compared letter for letter.

### 2.4 Links and submodules

A link to a file inside the project is read through and judged like that file. A link to a
folder and a submodule are owned and counted, but their content is not read. A pattern
that asks anything of content — `contain`, `not_contain`, or a validator — and owns such
a path is an error; a pattern with only `description` and `files` may own it, and the
checks counted for that path are zero. A path whose content was not read satisfies no
demand about content. So one condition decides every such path: does the pattern ask
anything of the content? Without a demand nothing is read and there is no error — a
picture, a font, a file in the wrong encoding, a file with no read rights, a link to a
folder or a submodule. With a demand the check says what to do in the project:

```yaml
pic:
  description: A picture
  files: "*.png"
```

That pattern owns a picture without reading it. A pattern that asks for text in a
picture answers `not a text file, so its content cannot be checked: give it its own
pattern without demands`. An empty file is read as empty and a large file is read whole.

### 2.5 Design patterns

With examples: [design_patterns.md](design_patterns.md).

`.lekalo14/design_patterns.yaml` is optional. Each entry has a `description`, a `kind`
and a list `patterns`, and nothing else:

```yaml
channel:
  description: One way to reach a person
  kind: adapter
  patterns:
    - sender                 # exactly one
    - template+              # one or more
    - webhook | polling      # at least one of them
    - settings?              # one or none; name* is any number
```

| In the list | How many files |
|---|---|
| `name` | exactly one |
| `name?` | one or none |
| `name+` | one or more |
| `name*` | any number |
| `a \| b` | at least one of them, at most one of each |

A name is a pattern of `patterns.yaml` or another design pattern; a design pattern may not
contain itself, may not have the name of a pattern, and names each pattern once. The list
is written in a column: YAML does not take `?` inside brackets.

**Role.** After a name of the list may stand its role in the known pattern: `- payment_proxy: Proxy`,
`- template+: ConcreteStrategy`. A role is not required. It is strictly one constant of this `kind`, letter by
letter, from the column Roles of [design_pattern_kinds.md](design_pattern_kinds.md); any other word is an error
at its line that names the roles of the kind. `custom` has no roles. A role demands no file, so the lock does not
count a role that is changed or taken out.

| Field | Required | Value |
|---|---|---|
| `description` | yes | a text |
| `kind` | yes | strictly one constant of [design_pattern_kinds.md](design_pattern_kinds.md) |
| `patterns` | yes | the list, above |

**Kind.** The constant is a known pattern under the name its book gives it, or `custom`; it tells a
person and an AI how the files are meant to work together. A missing `kind`, or a word that is not
in the list, is an error at its line, and the error names the nearest constant.
`map` prints the purpose of the kind. A base written before 1.3.2 has no kinds, and the lock reads it.

**Copies.** The gaps that stand in every `files` of all the patterns of the list tell the
copies apart: with `channels/{channel}/...` everywhere, each value of `{channel}` is one
copy and is counted by itself. Without a common gap there is one copy in the project. A copy
exists as soon as one of its files exists, so the first file of a new copy names all the
others. No file, no demand.

**Errors.** A missing file is an error at the path to create, and a file too many is an
error at that file. The command prints the errors of one copy together, with their folder
said once; `lekalo14_check` returns each of them as one complete line. In
`exceptions.yaml` and in the debt their names are `needs <name>` and `one <name>`.

**The lock.** A name that left the list, a softer mark, one more name after `|`, copies that
are no longer told apart, and a design pattern that is gone are losses. A stricter mark, a
new design pattern, another description, another kind, another name, and a nested design pattern written
out in place are not.

`import` works as in `patterns.yaml`; an imported file holds design patterns only. What a
file says inside is not the matter of a design pattern: a line that must stand in it is a
`contain` of its pattern.

## 3. Validators and helpers

A validator is a small function about one file, in
`.lekalo14/validators/{folders}/{subject}_{check}.py` (folders optional), with the
function `{subject}_{check}(file)`. Its name in `validators:` is the path from
`.lekalo14/validators/` without `.py`, for example `integration/callback_signed`.
It gets one ready `file` object and returns `True` when the file is in order, or the text
of the error. Every name in the list is asked about every file of the pattern. The main
process never runs project Python: each used validator runs in its own child process,
the `BAD` probes first, then the files of the pattern, with helpers loaded once per
child and the main process reading every file's text once into its snapshot.

### 3.1 What a validator can and cannot do

A validator child is locked by the kernel. On Linux x86_64 and aarch64 it closes every
descriptor except the two protocol pipes, points standard input, output and error at
`/dev/null`, reads the validator and helper sources, loads the fixed standard modules,
empties `os.environ`, sets `PR_SET_NO_NEW_PRIVS` and installs a seccomp filter, and only
then executes the first line of project Python: the validator, every helper, every fresh
package and every `BAD` probe. The filter checks the architecture and permits only the
exact system calls needed to judge text in memory — reading and writing the protocol,
memory mapping, `futex`, the clock, `nanosleep`, `rt_sigreturn`, `rt_sigprocmask` and
`exit`/`exit_group`. Every other number gets `EPERM`. There is no `open`, `stat`,
`socket`, process creation, `kill`, `ptrace`, `prctl`, `io_uring` or `execve`.

So a validator cannot write, delete or rename a file, start a program, open a socket,
read `/etc/passwd` or `.git`, kill or trace another process, change its own filter, or
read the environment for `LEKALO14_CONSENT`. A refused action becomes an error with the
validator line and a Fix; a refused file access says exactly `a validator only judges
text; read another file of the project with file.open(path)`. Threads are refused too:
creating one needs a process system call that the filter does not allow. A validator
may loop until the configured timeout; the parent then kills its child and reports one
timeout error. It may use 1 GiB more address space than it inherited.

A validator or helper may import its project helpers through the private relative package,
the two package modules the `file` object already uses (`lekalo14.view` and
`lekalo14.gaps`, or `lekalo14` with those names), and this fixed standard-module list:
`re`, `ast`, `json`, `functools`, `pathlib`, `hashlib`, `tomllib`, `shlex`,
`urllib.parse`, `io`, `tokenize`, `collections`, `itertools`, `string`, `textwrap`,
`dataclasses`, `typing`, `enum`, `math`, `datetime`, `configparser`, `csv`, `html`,
`fnmatch`, `difflib`, `unicodedata`, `bisect`, `operator`, `copy`, `contextlib` and
`time`. Their lazy standard-library dependencies are loaded once in the parent before the
fork, so a child opens no library file after the lock. Any other import is one error
that names the module, the validator line and the available modules: `os`, `sys`,
`subprocess`, `socket`, `ctypes`, `resource`, `signal`, `shutil`, `uuid` and `tempfile`
are not available.

`file.open(path)` never touches the disk in the child. For a small check the child asks
the parent; for a larger check the parent's already-read snapshot is inherited through
the fork. The parent serves only a regular text file of this check's own list: the path
is root-relative, has no `..` and is not absolute, is not `.git`, is not ignored by this
check, resolves inside the project and is not a link leading outside it. It answers
`a file of the project, not ...: .git is not served`, `a file of this check, not the
ignored file ...`, `a file of this check, not ...`, `the link leads outside the
project` or `a path inside the project`, and a missing file is `FileNotFoundError`.
The parent answers these reads in the middle of `ask` and `ask_many`, answers texts
larger than the pipe buffer, limits one line from the child and the number of missing
reads, and treats rubbish, an endless line, a false id or thousands of missing reads as
one error without dying. The child keeps what it got in memory for the check, and the
parent keeps its answer in the check's cache, so no project file is read twice.

`Path.is_dir()` and `file.open()` are the only questions about the project that might
seem to read a folder. The first is answered from the check's own file list, not from
the disk: a folder with no file of this check answers `False`, a path outside the
project raises the same guidance `PermissionError`, and neither touches the disk.
`file.path`, `file.root`, `file.path.relative_to` and string path work are pure path
objects. Without isolation — an unsupported system or architecture, or a kernel that
refuses the filter — `check` still runs validators as before and prints one note naming
the reason, but `check --base` stops in words before any project Python runs and exits
1. A project without validators or helpers neither probes nor prints the note. No
option or environment variable turns isolation off; only the check's own probe decides.

The check must stand in the deploy script before anything that runs project code —
install, build, tests and migrations. That code is not isolated; only the validator
children are.

Each line of the text is its own error, printed as the text alone after
the file and the line. A good text says what is wrong and what to do:
`the value '1.0.0' stands also in app/other.py on line 1: remove it from one
of the files`. A text that brings its own `Fix:` is printed as it stands. Nothing else is an answer: `None` (a forgotten
`return`), an empty text, a list, a generator, `False`, `0`, `1` are errors that say
"return True or the text of the error"; compare with `is True`. A function that raises
gives an error with file, line and Fix, not a traceback.

```python
# .lekalo14/validators/max_300_lines.py
"""A file has at most 300 lines."""

BAD = "x\n" * 301


def max_300_lines(file):
    """Nobody reads a long file to its end."""
    count = len(file.text.splitlines())
    return True if count <= 300 else f"{count} lines, at most 300"
```

The file holds the function of its name, written there (an imported name is an error that
says so), with a docstring, and `BAD`: one text, a list of texts and mappings, or a mapping of
paths to texts. In a mapping only the first file needs a text; later files may be empty. The system `validator`
pattern also requires the `BAD = *` assignment and the function by name, and forbids
`print(*`. `BAD` is a literal,
read without running the validator file. An empty text or an empty list is an error of the
validator. The function must return a non-empty error text for every sample; if a sample
gets through, the error names its number and its first line. One sample is enough when the
validator checks one thing; give one sample per thing it checks. Validators need no other
tests: the good examples are the files of the project. `BAD` is judged through the same
`file` object, in the validator's child process, before
the child answers for any file of the pattern.

A one-path BAD is also put in place of every file the pattern judges, in memory and never
on disk, with the rest of the project visible to `file.open` and `file.files`. If the
validator answers `True` there, ask the reverse question: put the judged file's text at the
BAD's own path and folder, as the BAD probe does. An error there means the validator judges
the place, not the text, so no door is claimed for this pair. `True` there means the text
decides, and it is an error:
`no_secret: has a back door. It lets its own bad example through for
app/mail_/send.py. Fix: remove the condition that treats this file differently.` If the
judged file's own text is wrong at the BAD's home, ask once more with the clean text
`x = 1`; `True` then also means the text decides. A pair where neither text gives `True` at
the BAD's home is not blamed and is named in `docs/weaknesses.md`. A BAD that maps several files is not put
in place of project files: it is a small project of its own, and no exact form without
false errors is known, so it is not guessed. With
`--base`, a changed validator or helper is also asked every BAD of the old version; one
old BAD it no longer catches is `max_300_lines: the new version is weaker. It no longer
catches the old bad example 2.` A changed validator or helper that still catches every
old BAD says `every old bad example is still caught` in its loss.

The `file` object has exactly these names, and no others:

| Name | What it is |
|---|---|
| `file.path` | the path of the file relative to the project root, as a `PurePosixPath`. It was absolute in an older version: `file.path.relative_to(file.root)` is now `file.path` alone, and the absolute path is `file.root / file.path` |
| `file.root` | the root of the project |
| `file.comment`, `file.code`, `file.text`, `file.anywhere` | the four places, the same text a pattern judges |
| `file.find("Documentation: *")` | the text standing in place of `*` on every fitting line of the three places (marks taken off) and of the raw lines; a line found both ways counts once, in file order; several `*` give tuples |
| `file.line("Version:")` | the number of the first line where the text stands in the raw file; with a `*` the text is read like a pattern line; not found is an error, not 0 or None |
| `file.open("docs/a.md")` | another file of the project as the same kind of object, by a root-relative path; a missing file or a path outside the project is an error the validator author understands |
| `file.files("app/**/*.py")` | the project files that fit, the same list `check` uses |

The object cannot be written to. A file is read and taken apart once in one check, however
many validators ask, also through `open`; a place is taken apart only when it is asked
for. `file.find` searches the lines of the three places with their marks taken off and the
raw lines; a line found both ways counts once, in the order of the file, and the closing
mark is not part of the answer. `file.files` takes the same path language as `files`.

A helper lives in `.lekalo14/helpers/{folders}/{subject}_{what}.py` (folders optional):
one function per file, named `{subject}_{what}`, and its docstring says what it is for.
The system `helper` pattern requires the function by name and forbids `print(*`. A
validator imports it through the package, with the helper's folders in the import:

```python
from ..helpers.code_hash import code_hash
from ..helpers.integration.text_clean import text_clean
```

A helper in a subfolder is named by its whole relative path without `.py`, for example
`integration/text_clean`; the same last name in two folders is two different helpers, and
messages show the whole path. A validator or helper path may not contain `..`, an absolute
path, a gap or a symbolic link, and a name has no `.py` suffix. A flat helper keeps the
flat import. Moving a validator or helper into a folder with the same text, and changing
the name in the pattern to match, is not a loss; moving it and changing its text is the
usual `text changed` loss. A helper that moves with the same text and only changes the
import path in its validator keeps the rules and the permission code.

The `.lekalo14/` folder is loaded as a package under a private name, so the relative import
works and the project's own `helpers` package never collides with it. The package ships no
helpers and `init` writes none. There is no limit on the number or size of validators and helpers; their names follow
the system `validator` and `helper` patterns. An unused validator or helper is not an
error; `map` may show it as unused. A changed helper is covered by the ratchet like a
changed validator, because it can weaken every validator that uses it, and `map` shows
which validators use a helper. A helper may keep an answer for one check with `functools.cache`;
nothing survives into the next validator's child or into the next check.

## 4. Data in a file

A link between files is data, and the data stands in the file itself. The pattern demands
it with `contain`; a validator takes it out and compares it. A link alone needs nothing
more, because `contain` is the check. Machine-written data carries the line
`generated by <name>, do not edit`; `check` never writes into a project file. The guide
shows a page that keeps a fingerprint of the code it describes in a comment at its end:

```yaml
page:
  description: A page about one tool
  files: "docs/tool/{name}.md"
  text:
    contain: "Search: *"
  comment:
    contain: "generated by page_fresh, do not edit"
  validators: page_fresh
```

## 5. The command and the checks

`lekalo14 check` is the way to work. The test below is optional, for those who want to
check in tests:

```python
from lekalo14 import lekalo14_check

def test_lekalo14():
    assert lekalo14_check(".") == []
```

Every string of the list is one complete error:

```text
tools/db_/db_read.py:1  Search: *: add the line
```

The package does four things and nothing else:

1. every file has a pattern, and every pattern that names it is judged, system first;
2. what must be in a file is there, what must not be is not, in all four places;
3. every validator answers `True`;
4. the patterns themselves are right, and nobody softens them without a person's consent
   (the ratchet, exceptions with reasons, debt, the permission code of § 6).

The validators of a file are asked only after all its `contain` and `not_contain` lines
have passed, so a missing line gives one error, not two. The lines of all four places are
asked first. The check runs in two phases: phase 1 checks the system configuration
against the project's `.lekalo14/` only — no git, no project files — and phase 2 reads
the project files once into a snapshot and asks each validator in its own child
process. `check --time` prints the two phase times and the slowest validators after
the statistics, in the same output.

The package knows nothing of tests, pages, imports or links between files beyond the data a
pattern and a validator describe. Do not pack: one statement on a line, no body behind the
colon, a docstring for every public function. The package proves that on itself through
its own `.lekalo14/`.

## 6. Exceptions, debt and the ratchet

```yaml
tools/old_/old_import.py:
  "Search: *": removed together with the old import in March
```

An error is named by what the pattern says: the line (`Search: *`, `# owner: *`), the
validator name, the ownership of the file itself or the pattern field. When several
patterns judge a file, the error name carries its pattern, for example
`Search: * (pattern tool)` or `tool: Search: *`; exceptions and debt stand per file and
pattern, so an exception for one never silences another. `debt.yaml` lists
in place of the reason what exactly is wrong: the text of the forbidden line or the line
that is missing. A count would let a new error take the place of a repaired one. An entry
that nothing needs is an error in both.

A red test can be made green in two ways: repair the code or soften the rule. The second
needs a person. The package takes the files as they are now and compares, for every file
of the base, the set of demands that judge it before and after. A demand is each
`contain` / `not_contain` line with its place and text, each validator with its arguments
and the hash of its validator file, its debt entry and its exception. The name of the
owner is not a demand: a demand that another pattern still makes on the same file is
kept. A change of owner is still a softening of its own and needs consent, worded as a
move: `app/payment_/pay.py: moved from pattern tool to payment, every demand kept`.
This includes a removed or narrowed pattern whose demand another pattern already makes:
the demand is kept, the list still says a move, and a person still consents. A demand
that no pattern keeps is listed separately, as before.

Softer is all of this, and each is an error until a person consents:

| Softer | What is lost |
|---|---|
| a pattern is gone | the pattern itself; its files are counted as moved or deleted |
| `files` is narrower | the files that no longer fit |
| `except` is wider | the files that became excepted |
| a file moves to another owner, or its pattern is renamed | the move for each file; every demand the new owner does not keep |
| a `contain` or `not_contain` line is gone from any of the four places | that line for the files of the pattern |
| a validator is gone | that validator for the files of the pattern |
| a validator or helper text changed or is gone | the old check, with the old and new text fingerprints; adding a `BAD` sample while the rest of the validator is the same is no loss, removing or changing one is |
| a new exception | the file and the error it permits |
| debt grew | the new debt |
| a file is deleted | every demand of that file |
| `format` is lower | the format itself |
| the profile in the settings is softer | the profile itself |

Adding a pattern or new files is always free. A new pattern, even a softer one, and new files under it are no
loss; the answer names every new pattern, its file count, and says when it demands nothing.
A new pattern over files that already had a pattern loses nothing whatever it says. A wide
empty pattern (`files: "app/**"`) that first covers files which had no pattern weakens the
first principle; the lock names it as a note,
`pattern X now covers files that had no pattern and demands nothing: a.py, b.py`, with the
exact newly covered files that were an error before. No exact rule without guessing stops
it: adding a pattern is free, and the note is the honest answer. A rename with the same
content loses nothing only when the target was not there at the
base, one target answers for one file, and the same pattern still keeps every demand. A
file renamed to another owner is still the same file when its content matches: it is
listed as moved, and every demand the new owner does not keep is listed on its new path.
A file deleted while another file with the same content already exists is a deletion, not
a rename.

"Before" is what passed the last deploy. The deploy names it with
`lekalo14 check --base deployed --deploy "$0"`. A softening pushed to the main branch without passing that
deploy is not "before". Without `--base`, the main branch is the early warning on a
developer machine: a loss is a warning with the losses, the code and the two
ways, the first line says the deploy will not pass, and the exit code stays 0;
the answer names the ref it compared with and says that the deploy decides by
its own base. An unreadable earlier description is an
error with `--base` and a warning without it. A `--base` that does not exist, or a shallow
clone that does not hold it, is an error, never a silent pass. The first run of a project
without any earlier description passes and says so. A commit is shown by its first 12
characters, in the lock line too.

A lost check is listed in words, and the list ends with a permission code: the first 12
hexadecimal digits of `sha256` over the resolved base commit, the sorted loss lines,
for every moved or loosened file the sorted set of demands that judge it now, and the
whole content of the rules that now stand: every pattern in its read form, the
exceptions, the debt, and the hash of every validator and helper. A comment or an order
of keys in YAML changes nothing. A demand is the same one the comparison counts: each
line with its place, each validator with its arguments and the hash of its validator
file, its debt and its exception. Because the present demands are part of the code,
adding a demand and then removing it after a person permitted the change gives another
code: no change that takes a demand away after the permission keeps the code. Any later
change of `.lekalo14/`, even a harmless one, needs a new code. The list of changed
validators and helpers holds both the old and the new text fingerprints, so another edit
gives another code. The same losses and the same present demands give the same code on
every machine. The hashes cover project validators and helpers; the built-in validators
ship with the installed package, so changing the package is a person's act on the
deploy server. The code is for exactly these rules: any later change of `.lekalo14/`
needs a new one.
The words are junior-readable: `app/pay.py: "Search: *" is no longer checked in its
comments (pattern tool)`; a deleted file says `app/send.py is deleted: "Search: *" is no
longer checked`; the same requirement lost on many files is one line with the number of
files and the first three.

The first line says `WARNING` without `--base` and `STOPPED` with it; the statistics follow,
then the losses in a `LOST` block: each loss, then the two ways — keep the rule or change
the rules for good with a person's permission code — and the sentence `The code is for
exactly these rules: any later change of .lekalo14/ needs a new one.` The lock block stays
whole and last; only notes follow it. In the deploy the first line says `STOPPED` and the
command exits 1 until the consent fits.

A person puts the code in the server's deploy settings; the deploy passes it as the
environment variable `LEKALO14_CONSENT`. The linter computes the code again. Spaces around
the value are cut off and capitals are accepted; an empty value is no consent. If they are
equal, the check passes and prints what was consented to. If they are not equal, the error
shows the losses and the code for them, and the deploy stays stopped. The code is read
nowhere else: no project file, no command option. A consent with no loss is a note, not an
error. The code says what was consented to; the person's consent is proven by the server
settings, which the agent cannot reach.
The guide states this openly, together with the other two conditions: the deploy installs
a pinned version of the package afresh, and the deploy command is not one the agent can
change. After a successful deploy the base moves and the old code is dead. In a real
deploy lekalo14 and its command stand on the server, not in the project.

The consent check lives in one small function. A second, stricter signature may join it
later; it is not built now.

`lekalo14_check()` in project tests emits the same warning as `check` without `--base`,
with the losses, the code and the two ways, and returns no loss errors, so
the suite stays green. The default base there is the main branch.

## 7. Profiles and commands

`lekalo14_check(root, profile=None, only=None)`

| Profile | Fails on | For |
|---|---|---|
| `soft` | every new error of a hard rule; old debt is forgiven, advice is printed as a warning | everyday tests, joining a project |
| `strict` | everything: debt and advice too | release, CI of a finished project |

When `profile` is omitted, the project's `profile` setting is used, and `soft` when
the setting is absent.

`project.yaml` may set `profile: strict` as the project's setting; a check with no
`--profile` uses it. A softer profile in the settings is a loss for the ratchet.

| `only` | What it checks |
|---|---|
| `files` | every file has a pattern, and every pattern that names it is judged |
| `structure` | the rules and validators |
| `patterns` | the YAML files themselves: blind or dead lines, validators, helpers, exceptions, debt, the ratchet |

Without `only` all three run. A mistake that makes the answer unreliable (no patterns, a
broken pattern file, unreadable files, failed git) is returned in every profile and with
any `only`.

| Command | What it does |
|---|---|
| `lekalo14 init` | reads the project and writes `.lekalo14/` (§ 7.1). In a project that has it: prints proposals for files without a pattern and changes nothing; with `--upgrade` it only says the newest format is in use. It ends `patterns.yaml` with a commented deploy pattern, naming a real project file when one already has `lekalo14 check` in its code, and writes `design_patterns.yaml` with an example in comments |
| `lekalo14 check [--profile …] [--only …]` | the same errors; exit 1 when there are any hard errors. `--changed`: only changed files. `--time`: print phase and validator times after the statistics. Without `--base`, a loss is a warning and exit 0; `--base <ref>`: compare with this commit in the ratchet, a loss is an error until the consent fits, and honour `LEKALO14_CONSENT`. `--deploy <command>` with `--base`: the command the person copies when the deploy stops; refused without `--base`. `--pay`: removes paid debt from the record |
| `lekalo14 map [path or design pattern]` | patterns, their files, and marks a pattern that checks only the place; for a path: every pattern that names it and the sum of their demands, each with its pattern; may show unused validators and helpers and which validators use a helper; for the name of a design pattern: the tree of everything inside it with the paths |
| `lekalo14 map --html [folder]` | writes the map of the whole project as one page, `.lekalo14/map.html`, over the former one; git does not see it. `--ignore PATH` leaves a file, or a folder with `/` at its end, out of the map and the analyzer, `--read PATH` takes that back, with every path of `ignore` that hides something there; both change only `.lekalo14/project_local.yaml` (§ 1.2) and may stand several times. The check does not use the page. With the package `lekalo14-analyzer` installed the page also holds the Design Pattern Analyzer; the check never uses that package. |

### 7.1 What init finds out by itself

Nobody writes these files from nothing. `init` proposes, the project corrects.

1. **Patterns**: files whose paths differ only in places become one path with gaps; a folder
   name repeated in the file name becomes the same gap.
2. **Lines**: a beginning that stands in the files of a pattern (`Search: `, `# … — …`,
   `def test_`) becomes a required line under `contain` of its place.
3. **Threshold**: a proposal needs at least 3 files and must hold for at least 9 of 10; the
   count is written beside it as a comment (`# 61 of 66`). The rest becomes debt, so `check` passes at once and the list of old errors is ready.
4. **Reasons**: a program cannot know why. `description` is written as `TODO`: a person
   writes in its place the entity which this pattern describes. A line that is missing
   becomes debt. The same project gives the same files, byte for byte. What `init` writes
   passes steps 1 to 3 before it is written; otherwise nothing is written.
5. **Deploy**: a commented example pattern `deploy` stands at the end of `patterns.yaml`;
   without `#` it demands `contain: "lekalo14 check --base *"` in the code of the deploy
   script. The line `lekalo14 check --base deployed --deploy "$0"` fits that demand. The
   pattern proves that the line is in the file, not that it stops the deploy; adding `|| true`
   after that line would open the lock. Without such a pattern `check --base` prints the
   note `no pattern watches the file that starts lekalo14; an example stands at the end
   of .lekalo14/patterns.yaml`. The note is not an error and goes away once a pattern has
   `contain` with the words `lekalo14 check` in `code` or `anywhere`.

## 8. Formats

| Number | What it says |
|---|---|
| `format` in `project.yaml` (1, 2, 3…) | by which contract these files are written and judged |
| version of the package | which code runs; every version reads every format from 1 to its own newest |

Format 1 is frozen with package 1.0.0, so it changes only with a new format number.
A newer format than the package knows is one clear error: which format is needed and that the
package must be updated. It is never read by guess.
