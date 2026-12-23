# lekalo14

> A lekalo is a tailor's template: the shape a part is cut by and checked against.

Every file of a Python project gets a declared pattern, and one function in
the tests checks the files, their structure and the links between them.
It returns a list of clear errors:

```text
tools/db_/db_read.py:1 tool -> doc: expected the file docs/tool/db_read.md, there is none. Fix: write it or correct "Documentation: {page}" in this file.
```

```python
from pathlib import Path

from lekalo14 import lekalo14_check

def test_lekalo14():
    assert lekalo14_check(Path(__file__).parents[1]) == []
```

## Join a project in five steps

1. `python -m lekalo14 init` — read the project, write `.lekalo14/` and the test.
2. Answer every `why: TODO` in `.lekalo14/patterns.yaml` and correct the patterns.
3. `python -m lekalo14 map` — see the patterns, their why and their links.
4. `python -m lekalo14 check --profile strict` — the project obeys its patterns.
5. `python -m pytest tests/test_lekalo14.py -q` — the check runs in the project's own suite.

The full guide, with the real output of each step, is in
[docs/guide.md](docs/guide.md). The [contract](docs/contract.md) describes
the files and the function; the [principles](docs/principles.md) say what
the package promises.

License: [MIT](LICENSE)
