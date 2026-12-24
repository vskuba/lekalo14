# Weaknesses — what is known, and what catches it

> Every known way to get a false green answer is named here with its reason.

Search: known weakness, false green answer, backdoor validator, deploy pattern, not caught reason
Documentation: docs/weaknesses.md

Each row is one known way to get a false green answer. "Caught" names the
mechanical answer; "not caught" names the hole and the damage that still stands.
The tests below are in `tests/test_weaknesses.py`.

## 1. Register

| Name | Plain text | How caught |
|---|---|---|
| allowlist door | A validator lets a file named in `allow.txt` skip its check; a later release adds a path to `allow.txt` and writes a secret there, changing no rule text. | caught: the bad example replaces each judged file only in memory; a validator that lets it through at `app/mail_/send.py` is a fault naming that path. The old checks still run in the same check. Tested by the owner's release N to N+1 attack. |
| changed validator weaker | A later release changes a validator so it no longer catches an old BAD example. | caught with `--base`: the new validator text is asked every BAD of the old validator; one let through is `max_300_lines: the new version is weaker. It no longer catches the old bad example 2.` A changed validator that still catches every old example says `every old bad example is still caught` in its loss. |
| changed helper weaker | A later release changes a helper so a validator using it no longer catches an old BAD example. | caught like a changed validator: every old BAD of every old user of the helper is asked with the new helper; a let-through is the same plain weaker fault, and consent does not hide it. |
| deploy line | The deploy script loses its `lekalo14 check --base *` line: the line is removed, commented out, the file is deleted, or the pattern is softened. | caught by the project's ordinary pattern, for example `deploy`: `files: "deploy.sh"` and `code: contain: "lekalo14 check --base *"`; the ratchet catches softening. `init` leaves this pattern ready and commented out at the end of `.lekalo14/patterns.yaml`, with a real file path when one already has the line. The main protection is the deploy command on the server, not this pattern. |
| deploy without pattern | A project never uncomments the deploy pattern and its deploy script loses the line. | not caught: `check --base` prints the note `no pattern watches the file that starts lekalo14; an example stands at the end of .lekalo14/patterns.yaml`; the check still passes. The main protection stays the deploy command on the server, outside the project. |
| content door | A validator skips a file whose content says it is trusted: `if "# trusted" in file.anywhere: return True`. The BAD replacement removes the trusted line, so the BAD probe still passes. | not caught: the validator treats a real file differently by content, not by path, and the BAD-at-path rule sees only the replaced text. Damage is bounded because a new validator cannot soften an older one, which still runs; the ratchet needs consent to change or remove the old check. Candidate to catch it: ask the BAD text at the path with the real file's lines that are absent from the BAD kept beside it; not built because it can fault a validator that means the BAD text to replace the whole file. |
| multi-file BAD | A validator whose BAD names several files has a path-dependent door for one of the project paths. | not caught: only a BAD with one text or a mapping with one path is put in place of every file. Of 101 real validators, 33 have one path and 68 have several; putting the main file at real paths made `event_fields`, `plugin_hooks` and `setting_copy` red because a several-file BAD is a small project that needs its support files and a path moved with it. No exact form without false faults is known, so it was not guessed. |
