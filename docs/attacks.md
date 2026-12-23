# Attacks — how one could get a green answer, and what stops it

> The checks cannot be stronger than the review of `.lekalo14/`. Everything outside that folder must not be able to weaken them.

| # | Attack | Answer |
|---|---|---|
| 1 | a pattern that accepts everything | `files` needs fixed text besides wildcards; a pattern that requires nothing must have the type `free` |
| 2 | a line that is always there or never looked at | proven on a made text, with and without the line; a line or a link that met no file is an error |
| 3 | the required words in a comment or a string | `docstring` or `code` in place of `text` |
| 4 | a quiet exception in the checked file | not supported: exceptions stand in `exceptions.yaml` with a reason |
| 5 | ignoring half the project, growing the debt by hand, deleting a rule | `check --base` names each one; the command never adds to an existing debt |
| 6 | a new fault in the place of a repaired old one | debt records what is wrong, not how many |
| 7 | empty answer from a broken run: wrong root, no git, no patterns, a rule that raises | each is an error, never an empty list |
| 8 | redirecting git by `GIT_DIR`, `GIT_INDEX_FILE` or a configured command | git runs without `GIT_*` variables and with `core.fsmonitor` off |
| 9 | file names with new lines, look-alike letters, a link out of the project | names are read NUL-separated; `{name}` is ASCII; a symbolic link out of the root is an error and is not read |
| 10 | code executed by checking | checked files are only parsed; only `.lekalo14/checks.py` runs, with the trust of the project's own tests |
| 11 | a search that hangs on a crafted line | no regular expressions; a gap never tries a choice twice, at most four `*` in a line, longer lines than 2000 are not read and named |
| 12 | secrets of a file in a public test log | an error shows the file and the line number, never the text that stands there |
| 13 | removing the test or patching the function in a test file | the built-in pattern `lekalo_test` wants the call; CI also runs `python -I -m lekalo14 check --base <main branch>` as a step of its own |
| 14 | a YAML file that runs code, blows up by references or means something else than it shows (`no`, a repeated key) | safe reading, values as text; tags, anchors and repeated keys are errors |
| 15 | lowering `format` to escape newer checks | `check --base` names it as a weakening |
| 16 | taking a file out of a built-in pattern with an empty one of one's own | it needs the type `free`, and `check --base` names it |

## Slips: what a person writes wrongly without wanting to

| Slip | What would happen | Answer |
|---|---|---|
| quotes forgotten: `text: # *` | YAML reads an empty value, the requirement vanishes | an empty value and a `#` after a value are errors |
| quotes forgotten: `- Search: rows` | YAML reads a table instead of a line | error: put the line in quotes |
| the same key twice | YAML keeps the last one | error with both lines |
| a gap misspelt in a link: `{pgae}` | the link can never be filled | error in step 2, before any file is read |
| a path too loose | wrong names pass | advice with the tighter path |
| a file moved into an ignored or `free` place | it is no longer checked | `check --base` names it |
| `Docs/x.md` for `docs/x.md` | works on one system, fails on another | names are compared letter for letter |

## Not closed

- A person who may change both the CI step and `.lekalo14/` without a review can switch the checks off.
- A line can be there and say nothing (`Search: x`), a test can be there and prove nothing. The package checks form and links, not sense.
- `init` describes the project as it is: a bad habit that nine files of ten share becomes the pattern. Someone has to read what it wrote once.
- Rules that are too strict are answered with exceptions. Their number in `map` is the sign to change the pattern.
