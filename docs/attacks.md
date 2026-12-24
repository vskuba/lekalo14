# Attacks — how one could get a green answer, and what stops it

| Softening: what the agent does | What the linter answers |
|---|---|
| deletes a pattern and adds two useless empty patterns | every lost check of the deleted pattern is named; both new patterns are named with their file count and that they demand nothing; the loss needs the person's permission code |
| deletes a strict file or renames it under a new empty pattern | every demand of the old file is a loss, worded as a move when the content matches; the new pattern is named with its file count and that it demands nothing; the loss needs consent |
| writes the permission code into a project file | the code is read only from the deploy's `LEKALO14_CONSENT`; in `.lekalo14` it is an unknown field or file, and elsewhere it is ordinary data, so the loss is still an error |
| uses a permission code for one loss together with one more loss | the code is recomputed over every sorted loss and the present demands of each moved or loosened file; the mismatch shows both codes and both lists of losses |
| uses an old permission code after the base moved | the code includes the resolved base commit; the mismatch shows both codes and the old code is dead |
| changes `.lekalo14/` after a person gave the code, even harmlessly | the code includes the whole content of the rules that now stand; a comment or key order changes nothing, any real rule change asks for a new code |
| renames a file honestly, keeping its content and pattern | no loss: a rename with the same content loses nothing only when the target was not there at the base and one target answers for one file; the check passes |
| deletes a file while another file with the same content exists | a deletion, not a rename: the lost checks of the deleted file are named and need consent |
| deletes a file with the right consent | the lost checks are listed, the matching code passes and prints what was consented to |
| loses a `contain` or `not_contain` line in any of the four places | that line for every file of the pattern is a loss, with its place and exact text |
| narrows `files` | every file that no longer fits is a loss, check by check |
| widens `except` | every file that became excepted is a loss, check by check |
| moves a file to a new pattern, keeps its demands, and removes a demand after the permission | the move is listed as a move with every demand kept and still needs consent; the code also covers the set of demands that judge the file now, so removing a demand, or adding one and removing it later, gives another code |
| removes a validator | that validator for every file of the pattern is a loss |
| changes or removes a validator or helper text | the old check is a loss; the list holds both the old and new text fingerprints, so another edit gives another code; adding a `BAD` sample while the rest of the validator is the same is no loss, removing or changing one is; with `--base`, a new validator or helper that no longer catches an old BAD example is `the new version is weaker. It no longer catches the old bad example N.` even with consent, and a changed one that still catches all old examples says `every old bad example is still caught` |
| lets its own BAD through at one real path (an allow list, a name check, a condition on the file) | a one-path bad example is put in place of every judged file only in memory, with the rest of the project visible; a `True` at a path is asked the reverse question, the judged text at the BAD's own path and folder: an error there means the place decides and no door is claimed, while `True` there (also with the clean text `x = 1` if the judged text is wrong) is `no_secret: has a back door. It lets its own bad example through for app/mail_/send.py.` A multi-file BAD is not so checked; the register of known holes is `docs/weaknesses.md` |
| removes, comments out, deletes or softens the deploy line | the project's ordinary pattern for the deploy script (`files: "deploy.sh"`, `code: contain: "lekalo14 check --base *"`) and the ratchet catch it; the deploy command is `lekalo14 check --base deployed --deploy "$0"`. The pattern proves that the line stands there, not that it stops the deploy; putting `|| true` after it would open the lock. Without a pattern `check --base` prints only the note that no pattern watches the file that starts lekalo14. The main protection is the deploy command on the server |
| adds a new exception | the file and the error it permits are a loss |
| grows debt | the new debt is a loss; old debt only shrinks |
| ignores a folder or file | the new ignore is a loss, with the checks it hides |
| lowers `format` | the format itself is a loss |
| makes the profile in the settings softer | the profile itself is a loss |
| adds a new pattern, even a softer one, and new files under it | no loss: adding is always free; the answer names the new pattern, its file count, and says when it demands nothing |
| adds a new pattern over files that already have one, whatever it says | no loss: adding a pattern loses nothing; every pattern that names a file judges it and demands only add up |
| adds a wide empty pattern (`files: "app/**"`) so new files never lack a pattern | no loss, but the lock names it as a note with the exact old unowned files it now covers: `pattern X now covers files that had no pattern and demands nothing: ...`; no exact rule without guessing stops it, because adding is free |
| removes or narrows a pattern while another still makes the same demand on a file | the demand is kept, the list says a move, and it still needs a person's consent |
| writes one validator with the same arguments in two patterns | it runs once and answers for both; each error names its pattern |
| gives a file two patterns with different gaps | each pattern judges with its own captures; an error names the pattern that failed |
| puts contradictory exact demands in two patterns | one error of the patterns, naming both, not an error of the file; exceptions and debt cannot silence it; nothing is guessed when the words differ |
| writes an exception or debt for one pattern of a file | it stands per file and pattern, for example `Search: * (pattern tool)`; an exception for one never silences another |
| adds a `BAD` sample to a validator while the rest is the same | no loss: the check can only become stricter; removing or changing a sample is a loss |
| takes a file out of a system pattern with an empty pattern of one's own | the system patterns keep `.lekalo14/**` and `test_lekalo14.py`; a project pattern adds demands, it never takes one away; the ratchet names what the file lost |

The table is the answer for every softening kind: an agent cannot get a green
answer by adding easy checks, because demands are compared over the file,
never by number. Everything lekalo14 reads lies in the project and in the installed
package: the linter cannot judge an external resource, so it uses none. Two
projects that want the same pattern copy it. The details of the permission code,
the base and the deploy settings are in the contract § 6 and the guide. The code is for
exactly these rules: any later change of .lekalo14/ needs a new one.

## Other ways, and what stops each

| # | Attack | Answer |
|---|---|---|
| 1 | a pattern that accepts everything | `files` needs fixed text besides wildcards; a pattern with only `files` is place-only, and a new pattern is free and reported with its file count and whether it demands nothing; a wide empty pattern over old unowned files is named as a note with the exact files |
| 2 | a line that is never looked at | a pattern with no file is reported as demanding nothing; a required line that stands in no file fails every file of the pattern |
| 3 | the required words in a comment or a string | `comment`, `code`, `text` and `anywhere` are separate places; the answer names the place that was asked |
| 4 | a quiet exception in the checked file | not supported: exceptions stand in `exceptions.yaml` with a reason |
| 5 | softening instead of repairing: a rule deleted or loosened, half the project ignored, debt grown by hand | the ratchet: a check that existed before and is gone is an error until a person consents |
| 6 | a new error in the place of a repaired old one | debt records what is wrong, not how many |
| 7 | empty answer from a broken run: wrong root, no git, no patterns, a rule that raises | each is an error, never an empty list |
| 8 | redirecting git by `GIT_DIR`, `GIT_INDEX_FILE` or a configured command | git runs without `GIT_*` variables and with `core.fsmonitor` off |
| 9 | file names with new lines, look-alike letters, a path out of the project, a symlink in `.lekalo14/` | names are read NUL-separated; `{name}` is ASCII; a symbolic link out of the root is an error and is not read; a symlink anywhere in `.lekalo14/` is an error, at the base and now |
| 10 | code executed by checking | checked files are only parsed; only `.lekalo14/validators/**/*.py` and `.lekalo14/helpers/**/*.py` run. Each validator runs in its own child process under a seccomp filter: after closing every descriptor but the two protocol pipes, emptying the environment, pointing standard streams at `/dev/null`, reading the sources and loading the fixed standard modules, the child sets `PR_SET_NO_NEW_PRIVS` and installs an allowlist filter before the first line of project Python runs (validator, helpers, fresh package and `BAD`). The filter checks the architecture and permits only text and memory system calls, the clock and the protocol pipes; `open`, `stat`, `socket`, `fork`, `clone`, `execve`, `kill`, `ptrace`, `prctl` and `io_uring` get `EPERM`. `file.open` is answered by the parent only for a regular text file of this check's own list, never `.git`, an ignored file, an absolute path, `..`, a path outside the project or a link leading out; `BAD` samples live only in memory. A refused action is an error naming the validator line, with `a validator only judges text; read another file of the project with file.open(path)` for file access; the parent turns rubbish, endless lines, false ids and thousands of missing reads into one error and stays alive |
| 11 | a search that hangs on a crafted line | no regular expressions; a gap never tries a choice twice, a line of a megabyte is judged linearly |
| 12 | secrets of a file in a public test log | an error shows the file and the line number, never the text that stands there |
| 13 | removing the test or patching the function in a test file | the built-in pattern `lekalo_test` wants the call; CI also runs `lekalo14 check --base <main branch>` as a step of its own |
| 14 | a YAML file that runs code, blows up by references or means something else than it shows (`no`, a repeated key) | safe reading, values as text; tags, anchors and repeated keys are errors |
| 15 | lowering `format` to escape newer checks | a newer format is refused; the ratchet names the lost checks of the older description |
| 16 | taking a file out of a system pattern with an empty one of one's own | `.lekalo14/**` and `test_lekalo14.py` stay with their fixed system patterns; a project pattern adds demands to a system pattern and the ratchet names what it lost |
| 17 | hiding a loss behind many new easy checks | the lists are compared, not their lengths |
| 18 | moving a file into an ignored place | the ratchet names the new ignore and its reason is required |
| 19 | a validator that is imported instead of written | the function must be written in its own file |
| 20 | starting the check as `python -m lekalo14` from the project | there is no such way to start: the module is gone, and Python answers `No module named lekalo14.__main__`; `python -m` put the project folder first in the path of imports, so a folder `lekalo14/` (or a file `yaml.py`) of the project ran instead of the installed program and the deploy was green |
| 21 | a project folder or file named `lekalo14`, not the running package | a phase-one system error before anything else, named `lekalo14/:1` with the fix; no `except`, `ignore`, debt or consent removes it; a symlink counts, and so does one git never sees |
| 22 | a file named like a standard module in the project root | the command does not put the project folder on the path of imports, and the children inherit that path; the parent reads `yaml` from the installed libraries, not from the project |
| 23 | `.gitattributes` with `export-ignore` or `export-subst` on `.lekalo14/` | the base is read from its objects, not from an archive, so attributes never apply; a base without `.lekalo14` is an error, not a first run |
| 24 | `git replace`, a `git` alias or `core.*` of the repository config | `git replace` is off (`--no-replace-objects`); aliases do not override the built-in names the check calls; `core.fsmonitor` and `core.untrackedCache` are off, and no read command runs a hook |
| 25 | hiding a weaker rule by moving it into an imported file | the lock compares patterns by name and content, not by file; an unchanged move loses nothing, and a move with a weakened rule is a loss whose BEFORE and AFTER name both files |
| 26 | two imported files with the same pattern name | an error names both files and both lines; the check stops before judging files |
| 27 | pattern names differing only by case or Unicode form | names compare letter for letter; look-alike names are distinct patterns, both judge their files, and neither shadows the other |
| 28 | importing a file through a symbolic link | a symlink on any component of the import path is an error at the import line, and the target is not read; a symlink anywhere in `.lekalo14/` is also an error |
| 29 | changing a file between reading and judging | a checked file that changes or vanishes during the check is an error naming the file; an imported pattern file is read once into the snapshot, and a missing or unreadable one stops the check |
| 30 | a huge or deeply nested YAML file | values stay text, and nesting beyond a fixed depth is an error with the file and line; the check does not crash or recurse without bound |
| 31 | YAML anchors, aliases or tags across imported files | each file is read safely on its own; an anchor, alias or tag is an error with that file and line, and no reference crosses from one imported file to another |
| 32 | two validators or helpers with the same last name in different folders | each is a separate module and a separate name with its folder; both run, and messages show the whole path |
| 33 | a validator or helper path with `..`, an absolute path, a gap, a `.py` suffix or a symbolic link | an error at the pattern line or at the link; the file is not loaded and a name found only in a subfolder tells the full path to write |
| 34 | moving a validator or helper into a folder, with or without changing its text | the same text with the matching pattern name is no loss and keeps the permission code; changed text is the usual `text changed` loss; a validator that only follows a moved helper by its import path is not a loss |
| 35 | making a file unnecessary: `name` becomes `name?`, leaves the list, or gets another name after `\|`; the design pattern is deleted, renamed and softened, or moved to an imported file and softened | each demand of a design pattern is a rule of the lock; one that is gone is a loss, and a design pattern under another name counts only when it demands everything the old one did |
| 36 | joining the copies: a pattern without the common gap is added to the list, or the gap leaves the `files` of one pattern, so that a file of one copy answers for another | the gaps that tell the copies apart are a rule of the lock too: `its copies are no longer told apart by channel` |

The phase-one error of row 21 cannot run when the false folder already
runs in its place; it catches the folder on the developer's machine, in the
tests and in every deploy by the command. The single command is what closes
the hole. In a real deploy the server, not the project, holds lekalo14 and
its command. Known holes that are not closed, with their reasons, are in
[docs/weaknesses.md](weaknesses.md).

## Escape attempts

Tests in `tests/test_isolation.py` try these in a validator body, at validator import,
in a helper and in a fresh package. The result is the same: nothing on disk changes, the
parent's answer is right, and a lost rule is still named.

| Tried | What happened |
|---|---|
| import `os`, `subprocess`, `socket`, `ctypes`, `threading`, `shutil`, `resource`, `signal`, `tempfile` or `importlib`, directly, through `__import__`, through a helper or through a fresh package | one import error names the module, the validator line and the permitted standard modules; no project line runs before the kernel lock |
| `Path.write_text`, `Path.unlink`, `Path.rename`, `Path.read_text` of `/etc/passwd`, `.git` or an ignored file, in the body, at import and in a helper | kernel `EPERM`, turned into the guidance `a validator only judges text; read another file of the project with file.open(path)`; files and the git tag are unchanged |
| raw `open`, `openat`, `socket`, `kill`, `ptrace`, `prctl`, `memfd_create`, `execveat`, `io_uring_setup`, `io_uring_enter`, `clone`, `getcwd`, x32 numbers (`0x40000000 | n`) and the 32-bit `int 0x80` entry | the architecture check refuses the 32-bit entry and the exact-number table answers `EPERM` to every other call; the same run shows `EPERM` and errno 1 for each |
| finding the `os` and `sys` modules through the globals of a permitted module (`type(file).open.__globals__["os"]`), then `open`, `kill`, `fork`, `system`, `getcwd` or reading `LEKALO14_CONSENT` | the environment is empty in the child and every one of those system calls is denied; an ordinary Python function cannot turn its inherited `os` object into a new permission |
| garbage, an array, an endless line, a false id, a false read id, thousands of missing `file.open` calls, writing into a guessed descriptor or answering for another validator | the parent turns it into one error and stays alive; the child has only its own two pipes, every other descriptor is closed, and a forged answer on its own pipe only lets it lie about its own answer, which the validator can do by returning `True` anyway |
| a thread, a 2 GiB allocation, an endless loop, `SystemExit` in the middle, or a validator that prints a false `OK 0 lost` line with colour codes | `clone` is denied and `threading` is refused; the address-space limit gives `MemoryError`; the timeout kills the child and reports one timeout error; `SystemExit` is one error; stdout and stderr are `/dev/null`, so the false line reaches nobody |
| `file.open` with `..`, an absolute path, `/etc/passwd`, `.git/config`, an ignored file, a file outside this check's list, a directory, a missing file, a link leading out, a NUL, a huge text, or many calls in the middle of `ask_many` | the parent answers only its own list, refuses each of the others in words, answers a text larger than the pipe buffer, and stays alive; `BAD` samples exist only in memory |
| trying to reach the parent's snapshot through the inherited cache (`file._cache`) or any other memory of the forked parent | **stayed open**: a fork shares the parent's memory copy. It gives no disk write, no socket, no process and no answer for another validator; it is recorded in `docs/weaknesses.md` together with the validator's freedom to lie in its own answer |
| a kernel flaw or a system call the allowlist did not foresee | **stayed open**: no filter can prove a kernel bug away. Unsupported systems, architectures and a refused filter fail closed with `isolation_works()`; the release workflow runs these tests on `ubuntu-24.04-arm` as well as x86_64 |

## Slips: what a person writes wrongly without wanting to

| Slip | What would happen | Answer |
|---|---|---|
| quotes forgotten: `text: # *` | YAML reads an empty value, the requirement vanishes | an empty value and a `#` after a value are errors |
| quotes forgotten: `- Search: rows` | YAML reads a table instead of a line | error: put the line in quotes |
| the same key twice | YAML keeps the last one | error with both lines |
| a gap with a capital: `{Name}` | the name is not in the small letters the contract names | error: write the gap name in small letters |
| a path too loose | wrong names pass | a place pattern owns only its fixed shape; a new pattern is free and reported |
| a file moved into an ignored place | it is no longer checked | the ratchet names the new ignore |
| `Docs/x.md` for `docs/x.md` | works on one system, fails on another | names are compared letter for letter |

## Not closed

- Whoever may change the deploy settings and the CI step without a review can permit themselves everything. The permission code is a guard only while the server settings stay out of the agent's reach.
- A line can be there and say nothing (`Search: x`), a test can be there and prove nothing. The package checks form, not sense.
- `init` describes the project as it is: a bad habit that nine files of ten share becomes the pattern. Someone has to read what it wrote once.
- Rules that are too strict are answered with exceptions. Their number in `map` is the sign to change the pattern.
- A validator that trusts a marker in the file content, and a validator whose BAD names
  several files, are not caught at real paths; the reasons and the bounded damage are in
  [docs/weaknesses.md](weaknesses.md).
