# Guide: join an existing project in five steps

The project has `app.py` and a `README.md`. Five steps; the test is
green at the end. Each step shows its command and the real output.

## 1. Read the project and write the description

```sh
python -m lekalo14 init
```

```text
wrote: .lekalo14/links.yaml, .lekalo14/patterns.yaml, .lekalo14/project.yaml, tests/test_lekalo14.py
patterns: 1, files: 1
debt: 0 old fault(s)
TODO: 1 wait for a person
next: answer the TODO reasons, then run python -m lekalo14 check --profile strict .
```

`init` reads the project and writes `.lekalo14/` and the test that
calls `lekalo14_check`. It never overwrites a file that exists. The
patterns come from what the project already does; the rest is debt,
so the test is green at once.

## 2. Answer why each pattern exists

```sh
sed -i 's/^  why: TODO$/  why: The app module is the only entry point of the project./' .lekalo14/patterns.yaml
cat .lekalo14/patterns.yaml
```

```text
# 1 of 1
other:
  type: free
  why: The app module is the only entry point of the project.
  files: app.py
```

A program cannot know why a pattern exists, so `init` writes `TODO`.
Replace every `TODO` with a real reason, and correct the pattern by
hand where it does not fit. Everything that can weaken a check lives
in `.lekalo14/`, so one review rule guards it all.

## 3. See what the patterns cover

```sh
python -m lekalo14 map
```

```text
lekalo: type=free files=3 why=The pattern folder itself: its files are the only place checks may be…
lekalo_test: type=free files=1 why=The test that calls lekalo14_check must exist and compare its an…
other: type=free files=1 why=The app module is the only entry point of the project.
package: type=free files=0 why=Marks a folder as a package and does nothing else.
page: type=page files=1 why=Every Markdown page is checked for relative links and anchors by the pa…
repository: type=free files=0 why=Files whose names are fixed by git, Python and pytest: only the p…
hint: lekalo14 map <path> says which pattern a path belongs to
```

`map` lists each pattern with its type, file count and why. Before
writing a new file, run `lekalo14 map <path>`: it says which pattern
the path belongs to and what the file must have, also for a path that
does not exist yet.

## 4. Commit the description and check strictly

```sh
printf '__pycache__/\n' > .gitignore
git add -A
git -c user.name=you -c user.email=you@example.com commit -qm "join the project"
python -m lekalo14 check --profile strict
```

```text
(no output)
```

No output means the project obeys its patterns. The commit comes
first, so the ratchet has a history to compare against. `strict`
fails on debt and advice too; `soft` forgives old debt for everyday
runs.

## 5. Run the test in the project's own suite

```sh
python -m pytest tests/test_lekalo14.py -q
```

```text
1 passed in 0.05s
```

The written test calls `lekalo14_check` on the project root, from
any folder, so a pattern change that breaks a file fails in the
suite like any other test. One file stays under a required review:
`.lekalo14/allowed.yaml`, written by `check --allow` when a rule
softens. Put it in `CODEOWNERS`, so the last word is outside the
reach of whoever wrote the code.
