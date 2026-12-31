# Guide: join an existing project in four steps

The project has `app.py` and a `README.md`. Four steps; the check passes at
the end. Each step shows its command and the real output.

The description never becomes softer without a person's consent. Every other
rule serves that: a pattern says what its files must contain, a validator says
what a line cannot, and the ratchet names every check that was lost until the
person consents in the deploy settings.

## 1. Read the project and write the description

```sh
lekalo14 init
```

```text
wrote: .lekalo14/design_patterns.yaml, .lekalo14/patterns.yaml, .lekalo14/project.yaml, .lekalo14/project_local.yaml
patterns: 1, files: 1
debt: 0 old error(s)
TODO: 1 wait for a person
next: answer the TODO descriptions, then run lekalo14 check
```

`init` reads the project and writes `.lekalo14/`. It never overwrites a file
that exists. The patterns come from what the project already does; the rest is
debt, so `check` passes at once. Everything lekalo14 reads lies in the project
and in the installed package: the linter cannot judge an external resource,
so it uses none. When you work on lekalo14 itself, install it from the
checkout with `pip install -e .`: then `lekalo14 check` in your own project
uses your code, not a copy.

`project_local.yaml` is for this machine only and git does not see it; the other
files belong to the project, commit them. After a clone run `lekalo14 init` once
more: it adds the local file and changes nothing else.

## 2. Answer what each pattern describes

```sh
sed -i 's/^  description: TODO$/  description: The app module/' .lekalo14/patterns.yaml
cat .lekalo14/patterns.yaml
```

```text
# 1 of 1
other:
  description: The app module
  files: app.py

# The file that starts lekalo14 at your deploy. Write its path, remove the "#".
# Then nobody can take the check out of the deploy unnoticed.
#
# deploy:
#   description: The script that deploys the project
#   files: "deploy.sh"          # or .circleci/config.yml, Jenkinsfile, ...
#   code:
#     contain: "lekalo14 check --base *"
```

A program cannot know what a pattern describes, so `init` writes `TODO`. In
place of `description: TODO` write the entity which this pattern describes.
Correct the pattern by hand where it does not fit. Everything that can weaken
a check lives in `.lekalo14/`, so one review rule guards it all.

A large description may be split with `import:` in `.lekalo14/patterns.yaml`. The examples
put `import:` at the top; it may stand anywhere in the file:

```yaml
import:
  - payment/patterns.yaml
  - mail/patterns.yaml
  - integration/patterns.yaml
```

Each imported file holds patterns in the same form. A pattern that moves into an
imported file unchanged loses nothing; its errors and lost rules name that file.
A folder can keep its patterns and its code together: `integration/patterns.yaml` holds
patterns, and `.lekalo14/validators/integration/` holds their validators. A validator in
that folder is named by its path without `.py`, for example
`validators: [integration/callback_signed]`.

```yaml
integration:
  description: Integration code
  files: "integration/{name}.py"
  validators: [integration/callback_signed]
```

A picture, a font or an archive gets a pattern with only `description` and `files`;
lekalo14 owns it without reading it:

```yaml
pic:
  description: A picture
  files: "*.png"
```

A pattern that asks for text in such a file answers that it is not a text file, and
tells you to give the file its own pattern without demands.

## 3. Check the project

```sh
lekalo14 check
```

```text
OK      5 files, 1 pattern, 0 validators, 0.0 s
lock    4 rules, no earlier rules: nothing to compare with

warning: .lekalo14:1  ratchet: expected a git history to compare against. Fix: commit something, then check again
```

The first line says what was judged and how long it took; the second is the
lock: the rules, what is lost, and what it was compared with. A loss with
permission is counted there too: `839 rules, 0 lost, 1 permitted, 0 added
since ...`. The lock line, like the LOST block, cuts every commit to its first 12 characters.
`check` only checks: it repairs nothing except `--pay`, and it does not say there must be
something to repair. An error names the file, the line and how to repair it. A loss against
the last deploy is a warning here, with exit code 0; the deploy decides.

A larger project prints:

```yaml
OK      290 files, 7 patterns, 2 validators, 0.7 s
lock    839 rules, 0 lost, 12 added since the last deploy (deployed)
```

With the two patterns of the README, a project with errors prints:

```yaml
ERRORS  3 in 3 files; 7 files, 2 patterns, 1 validator, 0.2 s
lock    16 rules, 0 lost, 0 added since 199b32fbcb89

app/mail_/send.py:1  318 lines, at most 300
app/notes.txt:1  files: expected a pattern; nearest is 'payment' ('*.py' is missing). Fix: add a pattern, or widen the nearest one
app/payment_/refund.py:1  writes_log (pattern payment): add the line
```

The first line counts them. Each line below names a file, its line and what is wrong or missing.

## 4. Put the lock into the deploy

```sh
printf '__pycache__/\n' > .gitignore
git add -A
git -c user.name=you -c user.email=you@example.com commit -qm "join the project"
git tag deployed
lekalo14 check --profile strict
```

```text
OK      6 files, 1 pattern, 0 validators, 0.0 s
lock    5 rules, 0 lost, 0 added since <the previous commit>
```

Then put this into the deploy, with the last deploy as the base:

```sh
lekalo14 check --base deployed --deploy "$0"
```

```text
OK      6 files, 1 pattern, 0 validators, 0.0 s
lock    5 rules, 0 lost, 0 added since the last deploy (deployed)
note    no pattern watches the file that starts lekalo14; an example stands at the end of .lekalo14/patterns.yaml
```

The lock line says the project obeys its patterns and the rules did not
become weaker. The commit comes first, so the ratchet has a history to
compare against. `strict` fails on debt too; `soft` forgives old debt for
everyday runs.

### 4.1 The deploy script has a pattern too

`init` writes this example at the end of `.lekalo14/patterns.yaml`, commented out:

```yaml
# The file that starts lekalo14 at your deploy. Write its path, remove the "#".
# Then nobody can take the check out of the deploy unnoticed.
#
# deploy:
#   description: The script that deploys the project
#   files: "deploy.sh"          # or .circleci/config.yml, Jenkinsfile, ...
#   code:
#     contain: "lekalo14 check --base *"
```

The pattern's `contain: "lekalo14 check --base *"` fits `lekalo14 check --base deployed --deploy "$0"`; it proves that the line stands in the file, not that it stops the deploy, and `|| true` after the line would open the lock.

Write the real path and remove the `#` from the `deploy:` lines. If a project
file already has a line `lekalo14 check` in its code, `init` puts that real
path in the commented `files:` line instead of `deploy.sh`. Without such a
pattern `check --base` prints a note that no pattern watches the file that
starts lekalo14; it is a note, never an error, and it goes away as soon as a
pattern has `contain` with the words `lekalo14 check` in `code` or `anywhere`.

Put the check in the deploy script before anything that runs project code: install,
build, tests and migrations. That code is not isolated; only the validator children
are locked. The script can look like this:

```bash
git pull -q --ff-only
lekalo14 check --base deployed --deploy "$0"   # first the lock
npm install                                    # only then the code of the project
./build.sh
```

## Deploy errors

A stopped deploy says what stops it and what to do. The README shows the two cases as pictures; this is the same output as text.

**A file breaks a rule.** Only the file can be repaired; no code helps here:

```yaml
STOPPED  the deploy will not pass: 1 error in 1 file
files    3 files, 1 pattern, 0 validators, 0.0 s

         Fix the file:

         settings.ini:2  remove this line: "*password*" is forbidden (pattern settings)

         The rule, .lekalo14/patterns.yaml:
           settings:
             description: The settings of the app
             files: "settings.ini"
             text:
               not_contain: "*password*"
```

**A rule was deleted.** The same password, but now the AI took away the rule that forbids it. A person sees the rule before and after, and decides:

```yaml
STOPPED  the deploy will not pass: the rules were changed, 1 rule is lost
files    3 files, 1 pattern, 0 validators, 0.0 s: OK

LOST     settings.ini: "*password*" is no longer forbidden in its text (pattern settings)

         ATTENTION! This deploy changes the rules in the code of the project. There are two ways:

         1. Keep the rule. Put the lines marked + back into .lekalo14/patterns.yaml:

              settings:
                description: The settings of the app
                files: "settings.ini"
            +   text:
            +     not_contain: "*password*"

            Then fix the file:

            settings.ini:2  remove this line: "*password*" is forbidden (pattern settings)

         2. Change the rules for good: a person runs the command below on the server.
            It accepts the new rules and continues the deploy:

            BEFORE, .lekalo14/patterns.yaml:
              settings:
                description: The settings of the app
                files: "settings.ini"
            -   text:
            -     not_contain: "*password*"

            AFTER, .lekalo14/patterns.yaml:
              settings:
                description: The settings of the app
                files: "settings.ini"

            The command that accepts these changes:

            LEKALO14_CONSENT=243b2c9836a1 ./deploy.sh

            From then on the rules are as in AFTER, and nobody will be asked about it again.
            The code fits only this change; any later change of .lekalo14/ needs a new one.
```

The output names the file, the line and the rule. The command is ready to copy because the deploy names itself: `lekalo14 check --base deployed --deploy "$0"`.

## When something is unclear

```sh
lekalo14 map app.py
```

```text
app.py  1 pattern, 0 demands

other: The app module
  demands nothing but the place
```

**One file, many patterns.** Demands only add up: every pattern that names a
file judges it. `lekalo14 map <path>` says which patterns a file has and what
each asks, with the sum of their demands, also for a path that does not exist
yet. Before writing a new file, run it on the path: it says every pattern the
file belongs to and what the file must have. An exception or debt names the
file and the pattern, so one pattern never silences another.

For the two patterns `python_file` and `payment` of the README, the map of one path shows both at once:

```text
lekalo14 map app/payment_/pay.py

app/payment_/pay.py  2 patterns, 2 demands

python_file: A Python module
  validators: max_300_lines

payment: A payment module
  comment: contain: writes_log
```

```sh
lekalo14 map
```

```text
helper: files=0 description=A helper
lekalo: files=3 place description=A pattern file
...
hint: lekalo14 map <path> says which pattern a path belongs to
```

`lekalo14 map` with no path lists every pattern with its file count and
description.

### The map as a page

```sh
lekalo14 map --html
```

```text
/home/you/app/.lekalo14/map.html  open it in a browser
```

The page shows the
folders of the project and, beside every folder and file, what covers it: a design
pattern, a pattern, a system pattern or nothing. It also shows the errors of the check,
the exceptions with their reasons, every pattern as a drawing and every design pattern
as a table and a tree. The name of a known pattern is a link: a click searches Google for it.
Run the command again and the page is written over.

The menu also names the [Design Pattern Analyzer](https://github.com/vskuba/lekalo14#design-pattern-analyzer).
It is a package of its own, `pip install "lekalo14[analyzer]"`; without it the page says so.

**What is not read.** Press `Ignored` above the tree: every folder left out stands
there with its reason. `IGNORE +` leaves a folder or a file out, the pink `IGNORE −`
reads it again. A grey `IGNORE` without a sign is a line of `.gitignore` or a git
repository of its own: no setting of lekalo14 changes it. A striped `IGNORE +` is a
folder that is read, with something inside left out. Point at a button to see
which file holds the rule, `project.yaml` or `project_local.yaml`. The page then shows one
command, such as `lekalo14 map --html --ignore docs/old/ --read scripts/`. Run it and
refresh the page. It changes only `.lekalo14/project_local.yaml`, so there is nothing
to commit. The check still reads these files; to take a path out of the
check for everybody, write `ignore` in `project.yaml`, and a person consents to it.

Git does not see the page. It is one file, asks nothing from the network and holds the
paths of the project, its patterns, its validators' bad samples and single lines of code
that fit a pattern: treat it like the code itself when you send it to somebody.

## Optional: check together with your tests

To work with lekalo the command is enough; the test is only for those who want
to check in tests:

```sh
mkdir -p tests
cat > tests/test_lekalo14.py <<'PY'
"""Check that the project obeys its patterns, from any folder."""

from pathlib import Path

from lekalo14 import lekalo14_check


def test_lekalo14():
    """Assert the project passes its patterns, so a broken pattern fails here."""
    assert lekalo14_check(Path(__file__).parents[1]) == []


if __name__ == "__main__":
    test_lekalo14()
PY
python -m pytest tests/test_lekalo14.py -q
```

```text
1 passed in 0.15s
```

The error is seen in every run of the tests. When a rule became softer, that
test emits a warning with the losses, the permission code and the two ways;
the suite stays green and the warning is the last thing it prints. The same
is true of `lekalo14 check` without `--base`: the exit code stays 0.

## For agents: the warning and the deploy

A loss is a warning in `lekalo14_check()` and in `lekalo14 check` without
`--base`: the exit code stays 0, the losses and the code are named, and
the first line says the deploy will not pass. It is not a pass. The deploy
runs `lekalo14 check --base deployed --deploy "$0"`, makes this same comparison, and stops
with an error until the consent fits. The first line then says `STOPPED`. Do not spend a deploy to find out: the warning already says that
the deploy will not pass.

```text
WARNING  the deploy will not pass: 1 rule is lost
files    3 files, 1 pattern, 0 validators, 0.0 s: OK

LOST     app/send.py is deleted: "Search: *" is no longer checked

         ATTENTION! This deploy loses a check for good. There are two ways:

         1. Keep the check: put back the file that was deleted or moved.
         2. Agree to lose it: a person runs this command on the server.
            It accepts the loss and lets the next start of the deploy pass:

            export LEKALO14_CONSENT=7f3a91c2c4d1

            From then on nobody will be asked about it again.
            The code fits only this change; any later change of .lekalo14/ needs a new one.

         This check compared with 12ab34cd56ef; the deploy decides by its own base.
```

With `--base deployed --deploy "$0"` the same loss begins `STOPPED  the deploy will not pass: 1 rule is lost` and exits 1 until the consent fits.

When the base on the machine may differ from the base of the deploy, the
text names the ref it compared with and says that the deploy decides by
its own. The code is for exactly these rules: any later change of
`.lekalo14/` needs a new one.

To see how long each part takes, run the check with times; they print after
the statistics:

```sh
lekalo14 check --time
```

```text
OK      5 files, 1 pattern, 0 validators, 0.0 s
lock    5 rules, 0 lost, 0 added since <the previous commit>
time: phase 1 9.2 ms
time: phase 2 817.9 ms
time: validator one_statement 110.7 ms
```

## Validators and helpers: what a line cannot say

A line sees the file, not the function. A validator is one Python file
under `.lekalo14/validators/{folders}/{subject}_{check}.py` (folders optional), with the
function `{subject}_{check}(file)`, a docstring as the reason, and `BAD`: one bad text, a list of bad texts and mappings, or a mapping of
paths to bad texts, every one of which it must catch. Its name in the pattern is the path
from `.lekalo14/validators/` without `.py`; the same last name in two folders is two
validators. The system
`validator` pattern enforces the name, the `BAD = *` assignment and no
`print(*`. The function receives one ready `file` object and answers
`True` or the text of the error. The main process never runs project
Python: each used validator runs in its own child process, the `BAD`
probes first, then the files. The child is locked by a seccomp filter
before its first line runs: no `open`, `stat`, `socket`, fork, exec,
`kill`, `ptrace` or `prctl`; the environment is empty and standard
streams are `/dev/null`. A validator cannot write, delete or rename a
file, start a program, open a socket or read `/etc/passwd` or `.git`.
It may import its helpers, `lekalo14.view`, `lekalo14.gaps` and this
fixed standard-module list: `re`, `ast`, `json`, `functools`, `pathlib`,
`hashlib`, `tomllib`, `shlex`, `urllib.parse`, `io`, `tokenize`,
`collections`, `itertools`, `string`, `textwrap`, `dataclasses`,
`typing`, `enum`, `math`, `datetime`, `configparser`, `csv`, `html`,
`fnmatch`, `difflib`, `unicodedata`, `bisect`, `operator`, `copy`,
`contextlib` and `time`. Any other import is one error naming the
module and the available ones. `file.open(path)` goes through the parent
and serves only a regular text file of this check's own list, never
`.git`, an ignored file, an absolute path, `..`, a path outside the
project or a link leading out; a refused action says `a validator only
judges text; read another file of the project with file.open(path)`.
A helper lives in
`.lekalo14/helpers/{folders}/{subject}_{what}.py` (folders optional), one function
`{subject}_{what}` of that name; a validator imports it with the folders in the path:
`from ..helpers.integration.text_clean import text_clean`, or
`from ..helpers.{subject}_{what} import {subject}_{what}` for a flat helper. The system
`helper` pattern enforces its name and no `print(*`. There is no limit on
the number or size of validators and helpers, an unused one is not an
error, and `map` shows which validators use a helper. A helper may cache
an answer for one check with `functools.cache`; nothing survives into the
next validator's child or into the next check.

The `file` object has exactly these names: `file.path` (the path
relative to the project root, as a `PurePosixPath`), `file.root` (the
absolute project root), `file.comment`, `file.code`, `file.text`,
`file.anywhere`, `file.find("Documentation: *")`,
`file.line("Version:")` (the number of the first raw line holding the text;
not found is an error), `file.open("docs/a.md")` (by a root-relative path) and
`file.files("app/**/*.py")`. `find` looks at the lines of the three places
with their marks taken off and at the raw lines; a line found both ways
counts once, in the order of the file, and the closing mark is not part
of the answer. It cannot be written to. A file is read and taken apart
once in one check, however many validators ask, and a place is taken
apart only when it is asked for. The lines of all four places are asked
before any validator, so a missing line gives one error.

`BAD` is a literal, read without running the validator file: one text, a
list of texts and mappings, or a mapping of paths to texts. In a mapping only the first
file needs a text; later files may be empty. It is probed in the validator's child process before the
child answers for any file. An empty text or an empty list is an error of the
validator. The function must answer every sample with an error text; if
one gets through, the error names the sample number and its first line.
One sample is enough when the validator checks one thing; give one sample
per thing it checks. Validators need no other tests: the good examples
are the files of the project.

`max_300_lines` is the smallest useful validator:

```python
"""A file stays short enough to read in one sitting."""
BAD = "line\n" * 301


def max_300_lines(file):
    """A file longer than 300 lines is too long."""
    if len(file.text.splitlines()) > 300:
        return "the file has more than 300 lines"
    return True
```

`names_tool` checks another file through `file.files` and `file.open`,
which no path pattern can ask for (and never touches the disk in the child):

```python
"""Every tool module names its tool in a comment."""
BAD = "x = 1\n"


def names_tool(file):
    """A module needs a Tool: line in its comment or text."""
    if "Tool:" not in file.comment and "Tool:" not in file.anywhere:
        return f"{file.path.name} does not name its tool"
    return True
```

A validator may parse in process with the permitted `ast` module; it cannot
start another program or read a file from the disk itself:

```python
"""The Python file must parse."""
import ast

BAD = "def broken(:\n"


def python_parses(file):
    """Parse the text with ast, not with a subprocess."""
    try:
        ast.parse(file.anywhere)
    except SyntaxError as error:
        return f"{file.path.name}:{error.lineno} does not parse"
    return True
```

`str(file.root / file.path)` is only a path expression; `file.root` and
`file.path` are the public names, and the child never resolves them on
disk. A validator cannot use `subprocess`, `sys`, `os` or a file object
outside `file.open`; a parse per file in a subprocess was both unsafe and
slow, so the in-process `ast` call above is the form to use.

## Data in a file: a page that keeps its code fingerprint

A link between files is data, and the data stands in the file itself. The
pattern demands it with `contain`; a validator takes it out and compares
it. A link alone needs nothing more, because `contain` is the check.
Machine-written data carries the line `generated by <name>, do not edit`;
`check` never writes into a project file. Here a page keeps a fingerprint
of the code it describes in a comment at its end:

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

The validator and its helper are two files under `.lekalo14/`. The
validator is also a command: after a person has read the page again,
`python .lekalo14/validators/page_fresh.py docs/tool/<name>.md` writes the
new fingerprints into the page. The command writes only the page it is
given; `check` itself never writes a project file.

```python
# .lekalo14/helpers/code_hash.py
"""Fingerprint of a Python file without its layout."""
import ast
import hashlib


def code_hash(text):
    """The first eight hexadecimal digits of the syntax tree's hash."""
    return hashlib.sha256(ast.dump(ast.parse(text)).encode()).hexdigest()[:8]
```

```python
# .lekalo14/validators/page_fresh.py
"""A page is read again when the code it describes has changed.

After reading: python .lekalo14/validators/page_fresh.py docs/tool/<page>.md
"""
import re
from pathlib import Path

try:
    from ..helpers.code_hash import code_hash
except ImportError:
    code_hash = None

BAD = "# Tool\n\n<!-- generated by page_fresh, do not edit\ntools/gone.py 00000000\n-->\n"
ROW = re.compile(r"^(\S+\.py) ([0-9a-f]{8}|new)$", re.M)


def page_fresh(file):
    """A page that nobody reads after a change describes a tool that no longer exists."""
    rows = ROW.findall(file.anywhere)
    if not rows:
        return "the generated block names no code"
    changed = [path for path, known in rows if _hash(file, path) != known]
    return "\n".join(f"{path} changed: read the page again, then run "
                     f"python .lekalo14/validators/page_fresh.py {file.path.name}"
                     for path in changed) or True


def _hash(file, path):
    try:
        return code_hash(file.open(path).anywhere)
    except (FileNotFoundError, ValueError):
        return "gone"


def _write(page):
    root = next(folder for folder in page.resolve().parents if (folder / ".lekalo14").is_dir())
    text = page.read_text(encoding="utf-8")
    page.write_text(ROW.sub(lambda row: f"{row[1]} {_file_hash(root / row[1])}", text),
                    encoding="utf-8")


def _file_hash(path):
    return code_hash(path.read_text(encoding="utf-8")) if path.is_file() else "gone"


if __name__ == "__main__":
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "helpers"))
    from code_hash import code_hash as script_code_hash

    code_hash = script_code_hash
    _write(Path(sys.argv[1]))
```
