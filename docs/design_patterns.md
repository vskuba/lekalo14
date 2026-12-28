# Design patterns: files that stand together

A pattern of `.lekalo14/patterns.yaml` speaks about one file: where it lies, how it is named and
what stands in it. It cannot notice a file that is **not there**. A design pattern can: it says
which files make one whole thing, and how many of each.

<img src="img/design-files-dark.svg" width="100%" alt="A pattern looks at one file and cannot notice a file that is not there. A design pattern says which files make one whole thing: one pattern, one file with a tick, against the folder channels/sms/ with settings.py, sender.py, webhook.py and a missing template.">

It gives three things: the first file of a new thing names all the others, no needed file
disappears quietly, and the whole architecture is a short list a person or an AI can read.

## 1. The two files

`.lekalo14/patterns.yaml`, one pattern for each kind of file:

```yaml
screen:
  description: What the person sees
  files: "shop/{feature}/screen.py"
rules:
  description: The decisions of the feature, without the network
  files: "shop/{feature}/rules.py"
endpoint:
  description: Takes a request and gives the answer
  files: "shop/{feature}/api/{action}_endpoint.py"
schema:
  description: The fields of the request and of the answer
  files: "shop/{feature}/api/{action}_schema.py"
feature_test:
  description: Proves the rules
  files: "shop/{feature}/rules_test.py"
```

`.lekalo14/design_patterns.yaml`, which of them stand together:

```yaml
action:
  description: One action of the API
  kind: page_controller
  patterns:
    - endpoint
    - schema

feature:
  description: One feature of the shop
  kind: custom
  patterns:
    - screen?
    - rules
    - feature_test
    - action+                # the design pattern above, one or more
```

A design pattern has a `description`, a `kind` and a list `patterns`, nothing else. `lekalo14 init`
writes this file with an example in comments. Write the two files, then run
`lekalo14 check`: with no files yet it passes, and the first file you write names
all the others. A live one is
[ours](../.lekalo14/design_patterns.yaml): every picture on this page is drawn four times,
for two themes and two widths.

`kind` says which known pattern this is. It is required, and its value is strictly one constant
of [the list](design_pattern_kinds.md), where each one has its purpose and its book. The list
has 149 kinds: 148 known patterns from the books (Gang of Four, Fowler, Enterprise Integration
Patterns, POSA, Domain-Driven Design and the others named there) and `custom`. A word outside
the list is an error. `custom` exists for the rare set that follows none, and then the
description must say what it is for.

That is why the list is closed. A person or an AI that reads `kind: adapter` knows at once how
the files work together and can look the name up. Your own set is fitted to a known standard,
not the other way round. The check knows only the word: whether the code really is an adapter,
no exact check can say.

<img src="img/design-kind-dark.svg" width="100%" alt="Your files sender, template and webhook, the line kind: adapter in the middle, and the known pattern Adapter: turns one interface into the one the caller expects, from GoF, at the right.">

## 2. How many files

| In the list | How many |
|---|---|
| `rules` | exactly one |
| `screen?` | one or none |
| `action+` | one or more |
| `picture*` | any number |
| `webhook \| polling` | at least one of them, at most one of each |

Write the list in a column: YAML does not take `?` inside `[...]`.

A pattern of the list may say which part of the known pattern it plays:

```yaml
payment:
  description: Every call to the bank goes through one place
  kind: proxy
  patterns:
    - payment_contract: Subject
    - payment_proxy: Proxy
    - payment_bank: RealSubject
    - payment_words          # a helper, it has no role
```

The roles are constants, the names the book of the pattern gives them; each `kind` has its own, in the column Roles of
[the list](design_pattern_kinds.md). Any other word is an error. A role is not required: without it the
[analyzer](../lekalo14-analyzer/README.md) reads the role from the code, where the code shows it.

## 3. One design pattern inside another

Write its name in the list, as `action+` above. A name is looked up in both files: a pattern of
`patterns.yaml` is a file, a design pattern is everything inside it. That is why one name may
be given only once in the two files together. A design pattern may not contain itself.

`lekalo14 map feature` shows the whole tree with the paths, also in an empty project:

```yaml
feature: One feature of the shop
  screen?       shop/{feature}/screen.py
  rules         shop/{feature}/rules.py
  feature_test  shop/{feature}/rules_test.py
  action+: One action of the API
    page_controller, a known pattern: one controller for one page or action
    endpoint    shop/{feature}/api/{action}_endpoint.py
    schema      shop/{feature}/api/{action}_schema.py
```

<img src="img/design-nested-dark.svg" width="100%" alt="A design pattern inside another: feature contains screen, rules, rules_test and action; action contains endpoint and schema, with the files of each.">

`lekalo14 map` without a name lists the design patterns of the project.

## 4. Copies

Nobody writes how many features the shop has. Every `files` of the design pattern `feature`
holds the gap `{feature}`, so `cart` and `search` are two copies, each with files of its own. In
`action` the common gaps are `{feature}` and `{action}`: every action of every feature is a copy.

A copy begins with its first file. No file, no demand. When the patterns have no common gap,
the whole project is one copy.

For the `channel` example of the [contract](contract.md), 2.5, with
`channels/{channel}/...` in the files of its five patterns, `lekalo14 map channel` shows the
whole set before the first file is written:

```text
channel: One way to reach a person
  adapter, a known pattern: turns one interface into the one the caller expects
  sender      channels/{channel}/sender.py
  template+   channels/{channel}/{name}_template.py
  webhook     channels/{channel}/webhook.py
  or polling  channels/{channel}/polling.py
  settings?   channels/{channel}/settings.py
```

## 5. What the check says

The first file of the feature `search` is written, `shop/search/screen.py`:

```yaml
ERRORS  4 in 4 files; 9 files, 5 patterns, 0 validators, 0.1 s
lock    8 rules, 0 lost, 1 added since 96b6b7f2f146

feature search, create these files in shop/search/:
    {action} is a name you choose, the same in both files

    api/{action}_endpoint.py  Takes a request and gives the answer
    api/{action}_schema.py    The fields of the request and of the answer
    rules.py                  The decisions of the feature, without the network
    rules_test.py             Proves the rules
```

The feature `cart` is whole, and then gets half of a new action, `shop/cart/api/remove_endpoint.py`:

```yaml
ERRORS  1 in 1 file; 9 files, 5 patterns, 0 validators, 0.1 s
lock    8 rules, 0 lost, 1 added since 96b6b7f2f146

feature cart, create this file in shop/cart/api/:
    remove_schema.py  The fields of the request and of the answer
```

One file too many is an error at that file, and it says which one stands there already.
All errors are shown at once, grouped by copy.

An old project already has files that fit no design pattern. The check names each file and the
nearest pattern it could belong to:

```yaml
ERRORS  4 in 4 files; 8 files, 3 patterns, 0 validators, 0.1 s
lock    5 rules, 0 lost, 0 added since 96b6b7f2f146

shop/cart_rules.py:1  files: expected a pattern; nearest is 'endpoint' ('api' is missing). Fix: add a pattern, or widen the nearest one
shop/helpers/add_schema.py:1  files: expected a pattern; nearest is 'endpoint' ('{action}_endpoint.py' is missing). Fix: add a pattern, or widen the nearest one

feature cart, create these files in shop/cart/:
    api/add_schema.py  The fields of the request and of the answer
    rules.py           The decisions of the feature, without the network
```

The AI repairs them one by one, and the list gets shorter. What has to wait, a person writes
into `.lekalo14/exceptions.yaml` with the reason (section 7). In both cases the AI does not
guess: it sees the error, and the error says what to build. The lock keeps the architecture
afterwards.

## 6. The lock

`lekalo14 check --base <last deploy>` keeps design patterns like every other rule. Somebody
writes `feature_test?` in place of `feature_test`, so that the test is no longer needed:

```yaml
LOST     design pattern feature:
             feature_test is no longer needed
```

| Stops the deploy | Passes |
|---|---|
| a name taken out of the list | a new name, a new design pattern |
| a softer mark: `rules` to `rules?`, `action+` to `action*` | a stricter mark |
| one more name after `\|` | another description or `kind` |
| copies that are no longer told apart, because a common gap is gone | another name of the design pattern, with the same rules |
| a design pattern that is gone | a nested one written out in place, or moved to an imported file |

## 7. When a file has to wait

A person writes it into `.lekalo14/exceptions.yaml` with the reason. The name of the error is
`needs <pattern>` for a missing file and `one <pattern>` for one too many:

```yaml
shop/cart/api/remove_schema.py:
  "needs schema": the fields come next week
```

The lock asks for a consent here too: an exception is a rule that gets weaker.

## 8. Several files

`import` works as in `patterns.yaml`, and an imported file holds design patterns only:

```yaml
import:
  - shop/design.yaml
  - mail/design.yaml
```

## 9. What it does not do

lekalo14 looks after the architecture: the place, the name and the whole set of files. What the
code inside does is the work of your tests. A design pattern does not look inside the files. A
line that must stand in one is a `contain` of its pattern. Which class calls which, and whether
the code is right, is the work of the tests of the project.

The exact rules are in the [contract](contract.md), 2.5; the attempts to get past them in
[attacks](attacks.md), rows 35 and 36.
