# Changelog

A change that finds less is named first.

## 1.4.4

- The mouse on a find of the tab Found lights the circles that hold its functions, the others step back; on a
  heading it lights all finds of that pattern. The mouse on a circle lights the names of its finds in the list.
- A design pattern goes before a pattern of files: logic of a found design pattern is green also when a pattern
  of `.lekalo14` covers its file. The order is a described design pattern, a found one, a pattern of files, the rest.
- A design pattern that stands whole in one function names the circle of that function.
  Its page shows the files now and proposed. A big module is proposed as one file for a subject.

## 1.4.3

- The analyzer skips built JavaScript files, recognised by the average length of their lines: what it named
  in them before is no longer named.
- Two new kinds, `provider` and `module`, from a new source, the book Learning Patterns.
- The analyzer finds more in JavaScript without classes: Observer through a holder of functions, Strategy
  through a table inside a function, Provider through a context given out and read, Module through a function
  that gives back its inner functions.
- A new tab "Found" lists every find with its files and roles; a click opens its circle or marks its parts.
- A circle that holds only a part of a found pattern is drawn in green stripes; the pattern itself stays plain
  green. Its box says "Part of Provider pattern", with the roles of the files, the proposed structure and a
  button to the whole pattern. Before it said "No pattern yet".
- A circle opened from a list is always drawn: the slider no longer rounds past it.
- Logic in the declaration of a Go type, as a computed array size, no longer stops the Go part of the map.

## 1.4.2

- The page of the map has the same one header with and without the analyzer: the project, its folder,
  Download PNG and the theme.

## 1.4.1

- A tag on a list or a mapping, `files: !!seq ["a.py"]`, is an error, as on a value: the contract said so,
  the reader let it pass.
- A line that begins or ends with a gap that may be empty, `{name?}y` or `x{name?}`, is accepted. Before it
  was refused as a line that does not prove itself.
- The page of the map says why an installed analyzer did not read the project, for example that Node.js is
  missing. Before it said that the analyzer is not installed.
- The contract tells where a comment may stand after a value. The check of comments is the same.

## 1.4.0

- The Design Pattern Analyzer, a second package: `pip install "lekalo14[analyzer]"`. `lekalo14 map --html`
  then has one more page: it reads the code of a project in Python, PHP, JavaScript and TypeScript, Go, Java,
  C# or Rust, joins its actions into circles, names the design patterns it sees, shows the files such
  a pattern could have, and gives the architecture a score of 30. It starts from the design patterns of
  `.lekalo14`. Without the package the page says how to install it. The check does not use it.
- The page of the map has one header everywhere: the project, its folder, Download PNG and the theme.
- `lekalo14` without a command shows the help; before it ended with a traceback.
- Inside, the engine is built from design patterns of its own: one file per command, per language and per
  step of a draft, and the validator child is a proxy. The check and its output are the same.

## 1.3.9

- The page of `lekalo14 map --html`: a design pattern has a tab Project Files, the tree with the real files
  of the project at the left and the pattern of each at the right. The tree of folders names its columns.
  The column Design Patterns and Patterns lists the design patterns that lie in a folder at any depth, with
  the number of their copies, and the patterns of a file, each with its icon; Reset shows every file
  again. The menu names the helpers, and every helper has a page with the validators that use it. The
  trees show exceptions in a column of their own. Every table names its columns, and the name of a pattern,
  a validator or a helper carries its icon on every page. The check is the same.

## 1.3.8

- Reset on the map shows every file of the project again.

## 1.3.7

- A folder of the map says how many copies of a design pattern lie in it. The menu names the helpers, and
  every helper has a page.

## 1.3.6

- A folder of the map names its design patterns, a file its own patterns.

## 1.3.5

- The column of the map is called Design Patterns and Patterns.

## 1.3.4

- One column of the map names the patterns and the design patterns of a file, each with its icon.

## 1.3.3

- The map shows a design pattern with the real files of the project, and its trees name their columns.

## 1.3.2

- Every design pattern has a `kind`: the known pattern it follows, `registry`, `adapter`,
  `strategy` and the others of `docs/design_pattern_kinds.md`, or `custom`. A missing or unknown one is an
  error, so a project with design patterns adds one line to each. `lekalo14 map <name>` and the
  page of the map say what the kind is for, and on the page its name is a link to a Google search. Another kind is no loss for the lock.

## 1.3.1

- `lekalo14 map --html` writes the map of the project as a page, `.lekalo14/map.html`: the
  folders with what covers them, the errors of the check, the exceptions with their reasons,
  every pattern as a drawing, every design pattern as a table and a tree. Git does not see the
  page and it asks nothing from the network. The check does not use it. An older lekalo14
  calls `map.html` and `.gitignore` in `.lekalo14/` unknown files.
- A list of files to create says which part of a name is yours to choose: `{action} is a name
  you choose, the same in both files`.

## 1.2.1

- Design patterns look at each file once and not once for every copy: a project of 3000
  copies is checked in 2 seconds, before in 21.
- A broken rule whose line is `permission` or `ratchet` is no longer hidden when a person
  permits another loss.
- A project with `ignore`, a validator and 16 files or more is checked again.
- A stopped deploy says what to add also for a file of several patterns.
- A deploy stops when isolation is missing and the validators stand only in subfolders.

## 1.2.0

- Design patterns: `.lekalo14/design_patterns.yaml` says which patterns stand together and
  how many files of each (`name`, `name?`, `name+`, `name*`, `a | b`). The first file of a new
  copy names all the files that are missing. The lock keeps these rules like all others.
  `lekalo14 map <design pattern>` shows it as a tree with the paths, before the first file.
  In the terminal the names and the paths have their colours.
- `lekalo14 init` writes `.lekalo14/design_patterns.yaml` with an example in comments. A YAML
  file that holds only comments is an empty one, not an error.
- Every broken file is listed under `Then fix the files`; the list no longer ends after ten.
- An imported file may lie directly in `.lekalo14/`; before, only one in a folder was accepted.

## 1.1.0

- `import` in `.lekalo14/patterns.yaml` lists pattern files; it may stand anywhere in the
  file, and examples put it at the top. Each path stays inside `.lekalo14/`, and every
  imported file holds patterns in the same form. An unread YAML file, a duplicate pattern
  name in two files, and a path through a symbolic link are errors naming the real file
  and line.
- The lock reads imports in the base and the present tree. Moving a pattern between files
  unchanged loses nothing; removing an `import` loses every rule of its file; errors,
  `map`, `--profile`, lost rules and BEFORE/AFTER name the imported file.
- Validators and helpers may live in subfolders of `.lekalo14/validators/` and
  `.lekalo14/helpers/`. A name is the path without `.py` (`integration/callback_signed`),
  the function is the last part, and a validator imports a helper as
  `from ..helpers.integration.text_clean import text_clean`. The same last name in two
  folders is allowed; messages show the whole path. Moving code into a folder with the
  same text and updating the pattern name loses nothing and keeps the permission code.
- `lekalo14 init` still writes no `import`, and the old split form `patterns/<topic>.yaml`
  without `patterns.yaml` is read as before.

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
