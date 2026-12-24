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
| 10 | code executed by checking | checked files are only parsed; only `.lekalo14/validators/*.py` and `.lekalo14/helpers/*.py` run, each validator in its own child process, with the trust of the project's own tests |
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

The phase-one error of row 21 cannot run when the false folder already
runs in its place; it catches the folder on the developer's machine, in the
tests and in every deploy by the command. The single command is what closes
the hole. In a real deploy the server, not the project, holds lekalo14 and
its command. Known holes that are not closed, with their reasons, are in
[docs/weaknesses.md](weaknesses.md).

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
