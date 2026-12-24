# Changelog

A change that finds less is named first.

## 1.0.0

The first release.

- One command, `lekalo14 check`, compares every file of a project with the patterns
  in `.lekalo14/`. A file without a pattern is an error; many patterns can judge one file.
- The lock: `lekalo14 check --base <last deploy>` stops a deploy when a rule became
  weaker. It shows the rule before and after and the command by which a person changes
  the rules for good. `--deploy "$0"` makes that command ready to copy.
- Every validator and helper runs in isolation held by the Linux kernel: it gets text
  and gives an answer, nothing else. Where this is not possible, a deploy with
  validators stops.
- Every validator proves itself on its own bad example at every check.
- `lekalo14 init` writes the first patterns of a project, `lekalo14 map` says what a
  file has to have.
- Built-in validators: `internal.file_exists`, `internal.value_found`,
  `internal.value_unique`.
- Python 3.11 or newer; Linux and macOS, the lock with validators on Linux.
