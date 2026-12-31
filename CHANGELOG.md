# Changelog

A change that finds less is named first.

## 1.5.9

- The map shows a rule for a folder where git hides every file. The rule was written, but the row still offered plus.
- What git hides inside an ignored folder has no row of its own.
- A row pressed on the map says `not saved` until the command above the table is run.

## 1.5.8

- The map: a folder that is read but holds something left out by `ignore` has a striped `IGNORE +`, so a closed folder shows it too.

## 1.5.7

- The analyzer reads the same files as `check`: what git shows, without the paths of `ignore`.
  Before, it walked whole folders, so copies hidden from git, such as `.claude/worktrees/`, came into the logic and the score.
- The map shows what is not read: the chip `Ignored` on the page of the project puts every hidden folder into the tree with
  its reason: pink for a rule of `ignore`, grey for a line of a git ignore file or a git repository of its own. `IGNORE +`
  leaves a folder or a file out, `IGNORE −` reads it again, and a hint names the file of the rule; the page gives the command, `lekalo14 map --html --ignore … --read …`.
- `.lekalo14/project_local.yaml`, the settings of one machine: `init` writes it and hides it from git, it imports
  `project.yaml` and its `ignore` and `timeout` go instead of the ones there. The map and the analyzer follow its `ignore`;
  the check and the lock keep to `project.yaml`.

## 1.5.6

- A project in a subfolder of a git repository has a lock of its rules: `check` compares them with the earlier tree of that
  subfolder. Before, it said "no earlier rules" there, and a lost rule was not noticed.

## 1.5.5

- The analyzer finds the same as 1.5.4. Its signs moved: `signs/<pattern>/<language>.*`, a folder for a design pattern and
  in it a file for a language, so the folders show which patterns and languages are known.
- The rules of this repository describe that layout: a file of an unknown language or in a wrong place is an error.
- The package carries no test files, and a test names every source that would be missing in it.

## 1.5.4

- A class that keeps itself in the database is an Active Record now, no longer a Domain Model or a Repository, so those
  two may show fewer classes than before.
- New design pattern of the analyzer, Active Record, in all seven languages: a class that is a row of a table and saves
  itself. Either its base class of the library brings the saving, such as Eloquent, Django, Sequelize or Panache, or one
  of its own methods hands the object itself to the database.
- Page Controller finds more. In all languages the queries, mutations and subscriptions of a GraphQL schema count, each
  answers one action; a function that fills one field of a type does not. In Rust also the handlers declared by utoipa.

## 1.5.3

- Details of a design pattern always opens the page of that pattern. When its files were mostly lists and settings,
  a circle of another pattern opened instead. Such a page says why it has no circle of its own.
- The names of the YAML files in the menu of the map are orange, so they stand apart from the names of the patterns.

## 1.5.2

- The analyzer finds less where it guessed. Specification asks that the names of the rules speak of a verdict, such as
  errors or checks: functions that only gather data are no rules any more. In PHP a class is a Page Controller by its
  route, not by its name.
- PHP: tests, the folders `composer.json` loads only for development and the migrations of Doctrine and Laravel are no
  logic of the project, so they take no part in the circles and in the score.
- Three new signs of PHP. Strategy: Symfony gives one tag to a family of classes and the code picks one of them, also
  when their common class lives in a library. Page Controller: a class with a route of Symfony, FOSRest or Laravel.
  Domain Model: the classes Doctrine keeps.
- Every found pattern shows Now and Proposed. Proposed stays pressed and puts the proposed files beside the files of
  today, on a light green field; the other columns shrink into thin bars at the left. Pressed again it takes the
  files away and the columns open again. Both trees are drawn the same way. When the files are where they belong, both
  sides are the same and Proposed says so. A find without a circle of its own opens a page with its files.
- A circle in green stripes always names the pattern it is a part of. When two finds held its functions, its box said
  "No pattern yet".
- The map keeps the patterns `lekalo14 init` guessed apart from the patterns of the project: they stand in a section
  of their own, Drafts, with a grey icon. A draft becomes a pattern when its `TODO` gives way to a description.
- The analyzer finds more in Python. Strategy: also when the table goes to a helper that takes one by key, and the class
  taken when the key is unknown counts too. Template Method: also without classes, when one function gets its steps from
  three or more files.
- Three new signs of Python. Repository: three or more classes named so extend one base class, also when a library
  brings it. Page Controller: functions that answer the requests of a web framework, such as FastAPI or Flask. Data
  Transfer Object: classes of pydantic that only carry data.
- Java and C#: four new signs. Page Controller: classes with a route of Spring, JAX-RS or Micronaut, of ASP.NET Core or
  Razor. Domain Model: the classes JPA or a `DbSet` of Entity Framework keeps. Data Transfer Object: classes without work
  that come with a request, go back from a handler or carry the marks of a JSON library. Repository: the types of Spring
  Data, or three or more classes named so that extend one base.
- Go and Rust: three new signs. Page Controller: functions that answer the requests of gin, echo, chi, fiber, gorilla/mux
  or net/http, and of axum, actix-web, rocket or warp. Domain Model: the types GORM, diesel, SeaORM or sqlx keeps. Data
  Transfer Object: types without work that a framework reads from a request.
- JavaScript and TypeScript: four new signs. Page Controller: the handlers of Express, Fastify, Koa router and Hono, the
  marked methods of a NestJS controller, the route files of Next.js. Domain Model: the classes TypeORM, Sequelize or
  Mongoose keeps. Data Transfer Object: classes without work marked by class-validator or class-transformer, or the type
  of a NestJS `@Body()`. Repository: the types of TypeORM, or three or more classes named so that extend one base.
- TypeScript: short names of imports such as `@/shop` lead to their files. The nearest `tsconfig.json` or
  `jsconfig.json` explains them; `extends`, `references`, `paths` and `baseUrl` are read, and a file such as `index.ts`
  that only hands others on is followed. Before, these links were lost, and the patterns behind them too.
- Java, C#, Rust and JavaScript: tests take no part in the circles and in the score, as in PHP. The same for the
  migrations of Java, C# and JavaScript.
- Python files with a method called on an object kept in a list or a dict, or with `tuple[()]`, are not left out any more.
- The rule "A long file does one job" sees JavaScript, Go and Rust files with code outside the functions: before, that
  code counted as a function that ties everything together, and such a file was never named.
- The same rule no longer blames a class whose methods share a field they name without `this`, functions one table
  names, or a few small helpers in a long file of types.

## 1.5.1

- The analyzer reads every language of the project, not only the most common one. A language button opens the code of
  the project in that language, with its own circles and score; a language the project does not have is grey.
- The mouse on a colour of a circle's bar, or on its name below, shows a hint: what the colour means, how large it is
  here and, for green, how many parts of each found pattern stand here and the sign that proved it.
- The list Found names only what is new: a find whose files a described design pattern of the same kind already holds
  is no longer in it. Another pattern inside a described one stays.
- A project without a single function gets a plain sentence, on the page and in the terminal, instead of
  `Traceback`; a step that stops tells the reason itself.

## 1.5.0

- The analyzer names fewer circles by a likeness. Adapter, Builder, Template Method and Abstract Factory are now
  found by exact signs; where a language has the sign, a common parent class or methods named `build…` or
  `create…` prove nothing any more. A plain base class was called Template Method before.
- Nine design patterns have new exact signs, each language its own: Observer, Registry, Lazy Load, Template Method,
  Builder, Null Object, Adapter, Abstract Factory and Command. No name in the code is ever a proof. A sign that was
  not right in nine finds of ten on open projects is not in that language; the table in the README of the analyzer
  says which language finds what.
- A pattern in the list of a design pattern may say its role: `- payment_proxy: Proxy`. The roles are constants, each
  `kind` has its own from its book, and any other word is an error at its line. A role is not required, files
  without roles work as before. An older lekalo14 does not read a file with roles.
- The tabs of a design pattern stand in one order on every page: Tree, Project Files, Details, then the table of its
  copies. Tree opens first.
- A design pattern that follows a known one has the violet dots as its icon in the menu, the trees and the links
  of the map, one of your own (`custom`) keeps the two orange patterns.
- A circle that holds only a part of a described pattern says so: "Part of your design pattern page_making", with the
  roles of its files and the way to the whole one. It said "No pattern yet" before.
- The page of a design pattern has a third tab, Details: it leads to the circle of the pattern in the analyzer, with
  its files, their roles and its actions. A pattern without code, such as a set of pictures, shows
  its files there.
- Every known pattern the analyzer names has roles for its files, now also Repository, Plugin, Page Controller, Data
  Transfer Object, Domain Model, Gateway, Service Layer and Layers. The files of one part of a described pattern have
  one role: before, a file without a class of its own stood without it.
- Pipes and Filters is found in Python also when the filters stand in a list and a loop hands the answer of one to
  the next.
- An Abstract Factory is found in PHP and C# also when its contract is split over several interfaces.
- `lekalo14 init` works in a project with many files named like `UserRepository`, `package` or `import`: it proposed
  a name that lekalo14 keeps for itself and then refused its own proposal. The name is now `repository_file`.
- A C# project with long `?.` chains is read in a minute; it could take hours.
- A copy of the map no longer waits for a command that writes another file: under Assemble it names the file to open.
- On the map a forbidden line is grey, with the words "not here" on a file that keeps the rule. It is red only
  where it stands, with its line number. Until now every forbidden line looked like an error.
- The points of the score open with the mouse on the bricks, not on the whole row.
- A JavaScript file whose first line says "generated by" is not read: its logic stands in the files it was made from.
- A design pattern with a part that another find has taken is named where it is as whole as it gets.
  Until now all its circles stayed striped and none bore the name.
- A circle with a found pattern among other logic shows that pattern, its files now and proposed, and the way
  to the circle where it stands alone. It said "No pattern yet".
- The button Assemble has an icon and stands at the height of the slider. It copies the whole command, with the
  way into the project, so it runs from any folder; a green mark says it is copied. Then the page waits for the
  new map, renews itself when it is written, and a green mark blinks on the button.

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
