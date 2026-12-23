# Changelog

A change that finds less is named first.

## Unreleased

- Built-in validators: `internal.file_exists`, `internal.value_found` and
  `internal.value_unique`, in the package's own `.lekalo14/validators/`.
  A pattern asks them by the `internal.` prefix, with settings handed to the
  function by name; the ratchet compares the settings name by name.
- `file.line` is the number of the first line holding the text, or an error
  when none does.
- Every file is asked, not only the first hundred: the main process counts
  asked and answered per validator, and a difference is an error of the check.
- `check --time` shows each validator's own time.
