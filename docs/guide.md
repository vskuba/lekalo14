# Guide: join an existing project in five steps

The project has `app.py` and a `README.md`. Five steps, no hand-written YAML
until step 3, and the test is green at the end.

## 1. Create the folder and the test

```sh
python -m lekalo14 init
```

This writes `.lekalo14/` and `tests/test_lekalo14.py`. It never overwrites
a file that exists.

## 2. See what the patterns cover

```sh
python -m lekalo14 map
```

Patterns, their file counts and the links are printed. Files without a
pattern are named.

## 3. Give the project a pattern of its own

```sh
cat > .lekalo14/patterns.yaml <<'EOF'
app:
  why: The app module is found by its search line.
  files: "app.py"
  docstring: "Search: *"
EOF
```

Replace `app.py` with the real path of the project. A pattern is a few
lines: why, files, and the lines that must stand.

## 4. Check

```sh
python -m lekalo14 check
```

Exit 0 means the project obeys its patterns. Old faults can be recorded
as debt once, with `python -m lekalo14 check --pay` after they are fixed.

## 5. Run the test

```sh
python tests/test_lekalo14.py
```

The same check runs in the project's tests, so a pattern change that
breaks a file fails there too.
