# lekalo14-analyzer

The Design Pattern Analyzer. It reads the code of a project in seven languages and draws
its logic on the map that `lekalo14 map --html` writes: the classes, the calls between
them, and the design patterns the code follows, by the signs of each language.

Install it beside `lekalo14`:

```
pip install lekalo14[analyzer]
```

`pip install lekalo14` alone stays light: Python and PyYAML only. The analyzer adds
numpy and tree-sitter, and the readers of some languages need tools of the machine.

Run it through `lekalo14`:

```
lekalo14 map --html
```

When the analyzer is installed at the same version, the map also gets its page. Without
it, the map is exactly the plain one. Or run the analyzer on a project directly:

```
python -m lekalo14_analyzer ROOT --language py
```

`--language` may be php, py, js, go, java, cs or rust. Without it, the language with
the most code files among the git-tracked files is read. The page is built in a folder
of its own and written over the plain map in one move; when a reader is missing, the
plain map stays untouched and one line says what is missing.

## Languages

| Language | Reader | Needs on the machine |
|---|---|---|
| PHP | `scan.php` | php, and the `nikic/php-parser` package: in the project, or in the folder of `LEKALO14_PHP_VENDOR` |
| Python | `scan_py.py` | nothing: Python only |
| JavaScript / TypeScript | `js/scan_js.js` | node; the parser is vendored in the package |
| Go | `golang/scan_go.go` | go |
| Java | `trees/scan_tree.py` | tree-sitter and the Java grammar, installed with the package |
| C# | `trees/scan_tree.py` | tree-sitter and the C# grammar, installed with the package |
| Rust | `trees/scan_tree.py` | tree-sitter and the Rust grammar, installed with the package |

The add-ons of a project (Symfony, Laravel, Django, FastAPI, Node.js, React, Spring,
.NET) come from its manifests: `composer.json`, `pyproject.toml` or
`requirements*.txt`, `package.json`, `pom.xml` or `build.gradle`, `*.csproj`.

The analyzer package is `lekalo14_analyzer` beside the engine package `lekalo14`, at
the same version. Its sources live in `lekalo14-analyzer/` in the lekalo14 repository.
