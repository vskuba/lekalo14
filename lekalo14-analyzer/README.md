# lekalo14-analyzer

**Design Pattern Analyzer** for [lekalo14](https://github.com/vskuba/lekalo14). An old project already has an architecture, only nobody wrote it down. The analyzer finds it in the code and draws it:

<img src="https://raw.githubusercontent.com/vskuba/lekalo14/master/docs/img/map-whole-project.png" width="100%" alt="The page of the analyzer with the slider at 100 percent: the whole project lekalo14 is one circle. Inside it stand the design patterns Page making and Drafting, both Pipes and Filters, Validation, a Proxy, Commands, a Command, Lock, a Specification, Scanning, a Strategy, and Languages, a Strategy too, which holds smaller circles of its own; beside them the patterns Reader and Signs.">

This is lekalo14 itself: orange is a design pattern, blue a pattern, and the languages stand inside their Strategy.

## Install

```bash
pip install "lekalo14[analyzer]"
lekalo14 map --html
```

Open `.lekalo14/map.html` and choose **Design Pattern Analyzer** in the menu. The page needs no server and asks nothing from the network. Git does not see it.

When the code has changed, press **Assemble**: it copies the command that builds the page again.

It reads what git shows, without the paths of `ignore`. To leave a folder out, open **Overview**, press **Ignored** and then `IGNORE +` beside the folder: the list lies in `.lekalo14/project_local.yaml`, for your machine only.

## How it works

<img src="https://raw.githubusercontent.com/vskuba/lekalo14/master/docs/img/analyzer-dark.svg" width="100%" alt="Design Pattern Analyzer, the same code at three places of the slider. At 0 percent every dot is one small action: a condition, a loop, a call outside. At 35 percent alike actions have joined into methods and tasks. At 70 percent they are whole parts: Payment service, an Adapter, orange, described as a design pattern; Order storage, a Repository, and Discount rules, a Strategy, green, found by the analyzer; Order news, blue, a described pattern; and Reports, grey, without a pattern.">

1. **It finds the actions.** A condition, a loop, a default value, a call outside, a write to the database: every such place in the code is a dot. What counts as an action is a list of criteria. Every language has a ready set, frameworks add their own, and you switch single criteria on and off; the picture follows at once.
2. **You move the slider.** Alike actions join into methods, methods into tasks, tasks into parts of the project, and at the end everything is one circle.
3. **A circle gets its name.** When 70 % of its classes meet the criterion of a design pattern, the circle carries the name: Adapter, Repository, Strategy. From 45 % the name has a question mark, and the details say what is missing.
4. **It starts from what you described.** Orange is a design pattern of `.lekalo14`, blue is a pattern, green is what the analyzer found, violet is logic that repeats and has no pattern, grey is the rest.

## Look inside a circle

Click a circle to read what it is made of: its pattern, its actions, its parts and its files. The name of a known design pattern opens a Google search about it.

<img src="https://raw.githubusercontent.com/vskuba/lekalo14/master/docs/img/analyzer-circle.png" width="100%" alt="An open circle of lekalo14: Page making, 565 actions, 30 methods, 10 files. The box says: your design pattern page_making, 1 copy, the analyzer sees here Pipes and Filters. Under it the actions inside, List comprehension 134, Calculation 123, Condition 65, beside it the parts it is made of and the files of the folder steps.">

## From a find to a pattern

Where the analyzer found a pattern, **Proposed** shows the files it could have, each with its role from the book. It is a sketch to talk about, not an order:

<img src="https://raw.githubusercontent.com/vskuba/lekalo14/master/docs/img/analyzer-proposed.svg" width="100%" alt="The analyzer found the pattern Strategy in the file shop/delivery.py, which holds every way to deliver. Now: one file. Proposed: delivery.py with the roles Context and Strategy, and the folder carrier/ with courier.py, pickup.py and post.py, each a ConcreteStrategy, and a place for the next one.">

Move the code and write the pattern into `.lekalo14/design_patterns.yaml`. The circle turns orange and its lines stand beside it. From now on the check says at once when a file of it is missing or stands in the wrong place:

<img src="https://raw.githubusercontent.com/vskuba/lekalo14/master/docs/img/analyzer-described.svg" width="100%" alt="The same part after the work: a design pattern of your own. The circle Delivery is orange. The box says: your design pattern delivery, the analyzer sees here Strategy. Beside it the lines of .lekalo14 that describe it and the files with their roles: delivery.py is the Context, carrier/base.py the Strategy, courier.py, pickup.py and post.py are ConcreteStrategy. Architecture: 30 of 30.">

## Architecture: a score of 30

Ten rules, three points each. Three points: nothing breaks the rule. Two: up to 10 % of the code breaks it. One: less than half. None: half or more.

1. Repeated logic has one pattern.
2. The code keeps its own patterns.
3. Copies of a pattern do not use each other.
4. No piece of code is copied.
5. No files use each other in a circle.
6. No file uses more than 13 others.
7. No class stands deeper than 6 levels.
8. No function has more than 10 ways through it.
9. No function takes more than 10 values.
10. A long file does one job.

Click the score: every lost point says what to do and names the worst places.

<img src="https://raw.githubusercontent.com/vskuba/lekalo14/master/docs/img/analyzer-score.png" width="100%" alt="The page of the analyzer. On the left the languages and the criteria of logic, each with a number and a switch: Condition 2,039, Calculation 883, List comprehension 790. On the right the score is open, Architecture 26 of 30. No function has more than 10 ways through it, 1 of 3, to do: move the branches of these functions into smaller functions, and the five worst functions. No function takes more than 10 values, 2 of 3, and its four places.">

## Languages

| Language | Must be on your machine | Frameworks |
|---|---|---|
| Python | nothing more | Django, FastAPI |
| PHP | `php`, and `nikic/php-parser` in the project or in `LEKALO14_PHP_VENDOR` | Symfony, Laravel |
| JavaScript, TypeScript | `node` | Node.js, React, browser |
| Go | `go` | |
| Java | nothing more | Spring |
| C# | nothing more | .NET |
| Rust | nothing more | |

Every language of the project is read from the files in git. Each has its own button on the page, with its own circles and score; the one with the most files opens first, and a language the project does not have is grey. The frameworks come from the files of the project: `composer.json`, `pyproject.toml` or `requirements*.txt`, `package.json`, `pom.xml` or `build.gradle`, `*.csproj`. When something is missing on your machine, one line says what, and the other languages are read without it.

To read only one language, run the analyzer directly:

```bash
python -m lekalo14_analyzer . --language go
```

`--language` is one of `py`, `php`, `js`, `go`, `java`, `cs`, `rust`.

## Where the signs are

The signs live in `lekalo14_analyzer/signs/<pattern>/<language>.*`: a folder for each design pattern, and inside it one file for each language that knows the pattern. The files are `python.py`, `php.php`, `js.js`, `go.go`, `java.py`, `csharp.py` and `rust.py`. To see which languages know a pattern, list its folder:

```bash
ls lekalo14-analyzer/lekalo14_analyzer/signs/singleton
```

To add a sign, add `signs/<pattern>/<language>.*` (and register it in `golang/signs.go` for Go), then add its test beside it as `<language>_test.*`. Run the tests of that language: `pytest` for Python files, `node --test` for `*_test.js`, `go test ./...` for Go.

## Design patterns it knows by the code

Twenty-nine design patterns, each language by its own signs:

| Design pattern | Languages |
|---|---|
| Decorator, Proxy, Chain of Responsibility, Composite, Iterator, Singleton, Visitor, Strategy, Pipes and Filters, State, Observer, Registry, Lazy Load, Page Controller, Active Record | all seven |
| Template Method, Builder, Null Object | all but Go |
| Adapter | all but Python |
| Factory Method | all but Go and Rust, which have no inheritance |
| Abstract Factory | all but Java and Go |
| Command | PHP, Java, C#, JavaScript |
| Prototype | Python, PHP, Java, C# |
| Specification | Python |
| Repository | Python, Java, C#, JavaScript |
| Data Transfer Object | all but PHP |
| Domain Model | all but Python |
| Provider, Module | JavaScript |

No AI model takes part and nothing is guessed: the criteria are exact, and the same code always gives the same picture. What you find here is a good start for `design_patterns.yaml`; from then on the [check of lekalo14](https://github.com/vskuba/lekalo14#design-patterns) keeps it.
