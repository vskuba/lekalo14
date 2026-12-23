# lekalo14

> A lekalo is a tailor's template: the shape a part is cut by and checked against.

Every file of a Python project gets a declared pattern, and one function in the tests checks the files, their structure and the links between them. It returns a list of clear errors. The 14 is the number of [principles](docs/principles.md), not a version.

**Status: in development, not ready for use.** The contract is written, the matcher of paths and lines works; the rest follows the [plan](#plan).

```python
from lekalo14 import lekalo14_check

def test_lekalo14():
    assert lekalo14_check(".") == []
```

```text
tools/db_/db_read.py:1 tool -> doc: expected the file docs/tool/db_read.md, there is none. Fix: write it or correct "Documentation: {page}" in this file.
```

## How it works

```mermaid
flowchart LR
    P[Your project] -->|lekalo14 init| Y[".lekalo14/<br/>a few short YAML files"]
    Y -->|a person or an agent corrects| Y
    Y --> F["lekalo14_check()"]
    P --> F
    F --> E["[ ] or a list of errors"]
    E -->|in the tests| T[green or red]
```

1. `lekalo14 init` reads the project and writes the descriptions; nobody starts from an empty file.
2. You correct them and answer why each pattern exists.
3. The test holds the project to its own description from then on.

## What a description looks like

`patterns.yaml`: the thing itself, with gaps. There are no regular expressions.

```yaml
tool:
  type: code
  why: One module, one job; found by its name and run without opening the code
  files: tools/{topic}_/{topic}_{matter?}.py
  except: tools/*/*_test.py
  docstring:
    - "Search: *"
    - "Documentation: {page}"
  test: tools/{topic}_/{topic}_{matter?}_test.py
  doc: docs/tool/{page}.md
```

`type` is an abstract pattern of the package. The project describes its own files, and the type names what may not be forgotten: code has a test and a page, a test says what it proves, a setting says who reads it.

```mermaid
flowchart TD
    C["type code (package)<br/>demands: test, doc"] --> T["tool (project)<br/>tools/{topic}_/…"]
    C --> S["service (project)<br/>services/{name}.py"]
    G["type page (package)<br/>checks: title, links"] --> D["doc (project)<br/>docs/{folder}/{name}.md"]
```

```mermaid
flowchart LR
    tool["tool<br/>tools/db_/db_read.py"] <-->|same topic and matter| test["tool_test<br/>tools/db_/db_read_test.py"]
    tool -->|"the line Documentation: db_read"| doc["doc<br/>docs/tool/db_read.md"]
```

| File in `.lekalo14/` | What it holds |
|---|---|
| `project.yaml` | the format number and what is not checked |
| `patterns.yaml` | the patterns |
| `links.yaml` | links that no type demands: which pattern needs which |
| `exceptions.yaml` | allowed faults, each with a reason |
| `debt.yaml` | old faults; written by the command, only shrinks |

Patterns that are the same everywhere come with the package: its own configuration, the test that calls it, links in Markdown pages, `__init__.py`, and files with fixed names such as `pyproject.toml`.

## A closed circle: each step stands on a proven one

```mermaid
flowchart TD
    S1["1. YAML is valid<br/>fields, names, format"] -->|valid| S2["2. Declarations agree<br/>every line proves itself"]
    S2 -->|proven| S3["3. Every file has exactly one pattern"]
    S3 --> S4["4. Requirements and links"]
    S4 --> S5["5. Nothing is left over<br/>dead lines, exceptions, debt"]
    S5 --> R["list of errors"]
    S1 -->|errors| X1["stop: only these errors"]
    S2 -->|errors| X2["stop: only these errors"]
```

The package is its own first project: its files are described in its own `.lekalo14/` and checked by the same function.

What a machine cannot prove: that a description is wise. It proves that the project is what its description says; the reasons are written by people.

## Only towards stricter

```mermaid
flowchart LR
    O["description before"] --> L1["list of checks"]
    N["description now"] --> L2["list of checks"]
    L1 --> C{"is a check lost?"}
    L2 --> C
    C -->|no| G["passes"]
    C -->|yes| H{"a person permitted it?"}
    H -->|yes| G
    H -->|no| B["error: names every lost check"]
```

A red test cannot be made green by softening the rule: a check that existed before and is gone is an error itself.

## Profiles and commands

| Profile | Fails on |
|---|---|
| `soft` | new faults; old debt is forgiven, advice is a warning |
| `strict` | everything |

Each runs whole or in part: `only="files"`, `"structure"`, `"links"`, `"patterns"`.

| Command | What it does |
|---|---|
| `lekalo14 init` | reads the project and writes `.lekalo14/` and the test |
| `lekalo14 check` | the same check from the command line and in CI |
| `lekalo14 map` | shows patterns, files and links |

## Updates do not break a project

```mermaid
flowchart LR
    V1["format: 1"] --> N["newer package"]
    V2["format: 2"] --> N
    N -->|"files of format 1"| A1["the same errors as before"]
    N -->|"files of format 2"| A2["the new checks too"]
```

`format` in `project.yaml` says by which contract the files are judged. New checks come only with a new format, and the project decides when to move.

## Plan

**1. Foundation**
- [x] 14 principles, contract, list of attacks
- [x] One language for paths, lines and links, safe against crafted text

**2. Engine**
- [x] Reading and validating the YAML files
- [x] Every file has exactly one pattern; types and built-in patterns
- [x] Requirements: lines in text, docstring and code; forbidden lines; own check functions
- [x] Links in both directions; documentation pages; links inside Markdown
- [x] Exceptions, debt, profiles, `lekalo14_check`
- [ ] The ratchet: a description moves only towards stricter
- [x] Commands `check` and `map`

**3. Automatic start**
- [ ] `init` finds patterns, common lines and links, and records old faults as debt
- [ ] Proposals for new files in a project that is already described

**4. Proof**
- [x] The package checks itself: strict, no debt, no exceptions
- [ ] A test for each principle and each of the [19 attacks](docs/attacks.md)
- [x] A frozen sample project of format 1
- [x] About 1000 files in under 2 seconds

**5. Trial on real projects, version 0.x**
- [ ] A project of agent tools: `soft` first, then `strict`
- [ ] A framework with plugins, in place of its own pattern engine
- [ ] Corrections of the contract by what was awkward

**6. Version 1.0.0**
- [ ] Format 1 is frozen
- [ ] Guide: join a project in five steps
- [ ] Release

## Documentation

- [Principles](docs/principles.md): what the package promises
- [Contract](docs/contract.md): the files, the function, the commands, versions
- [Attacks](docs/attacks.md): how one could cheat and what stops it

License: [MIT](LICENSE)
