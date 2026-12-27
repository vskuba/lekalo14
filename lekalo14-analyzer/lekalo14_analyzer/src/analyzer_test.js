// node --test src/analyzer_test.js
const test = require("node:test"),
  assert = require("node:assert"),
  fs = require("fs"),
  path = require("path");
const source = fs.readFileSync(path.join(__dirname, "analyzer.js"), "utf8");

function choiceOf() {
  const start = source.indexOf("const choiceOf = sign =>"),
    end = source.indexOf("\n  // { path: role }", start);
  assert.ok(start >= 0 && end > start, "choiceOf is in analyzer.js");
  const DT = {
    pw: {
      strategy: { choice: "Context", contract: "Strategy", shared: "Strategy", variant: "ConcreteStrategy" },
      state: { choice: "Context", contract: "State", shared: "State", variant: "ConcreteState" },
      prototype: { choice: "Client", contract: "Prototype", shared: "Prototype", variant: "ConcretePrototype" },
      factory_method: { caller: "Creator", contract: "Creator", shared: "Creator", variant: "ConcreteCreator" },
      pipes_and_filters: { chain: "Pipe", contract: "Filter", shared: "Filter", variant: "Filter" },
      specification: { contract: "Specification", variant: "Specification" },
      decorator: { contract: "Component", shared: "Decorator", variant: "ConcreteDecorator", other: "ConcreteComponent" },
    },
  };
  return eval(source.slice(start, end) + "; choiceOf");
}

test("the chooser's role comes from the pattern dictionary, no invented role", () => {
  const of = choiceOf();
  const sign = kind => [kind, "TABLE", "src/choice.js", 12, 3, [], [["one", "src/parts.js"]]];
  assert.equal(of(sign("strategy")).role, "choice");
  assert.equal(of(sign("state")).role, "choice");
  assert.equal(of(sign("prototype")).role, "choice");
  assert.equal(of(sign("factory_method")).role, "caller");
  assert.equal(of(sign("pipes_and_filters")).role, "chain");
  assert.equal(of(sign("specification")).role, undefined);
  assert.equal(of(sign("decorator")).role, undefined);
  assert.equal(of(null), null);
});

test("the file that makes the choice stands in the Files list once, with its role", () => {
  const at = (needle, from) => source.indexOf(needle, from);
  const under = at("function filesUnder", 0);
  assert.ok(at("found.set(sign[2]", under) > under, "the choice file is added");
  assert.ok(at("!found.has(sign[2])", under) > under, "no duplicate row when the file is already there");
  assert.ok(at("choiceOf(sign)?.role", under) > under, "only finds with a chooser role add it");
  const roles = at("function rolesToday", 0);
  assert.ok(at("words[choice.role]", roles) > roles, "the role comes from the same dictionary");
  assert.ok(at("!roles.has(choice.place)", roles) > roles, "the first role of the file stays");
});

function buildFoundList() {
  const start = source.indexOf("const buildFoundList = (finds, circles) =>"),
    end = source.indexOf("\n  // the files of a sign", start);
  assert.ok(start >= 0 && end > start, "buildFoundList is in analyzer.js");
  const patternName = k =>
    k
      .split("_")
      .map(s => (s == "of" || s == "and" ? s : s.charAt(0).toUpperCase() + s.slice(1)))
      .join(" ");
  return eval(source.slice(start, end) + "; buildFoundList");
}

const find = (kind, name, place) => ({ kind, name, place, files: [], methodPositions: new Set(), largestNode: -1 }),
  circle = (kind, node, weight, description) => ({
    kind,
    name: "Circle " + node,
    description,
    weight,
    node,
    largestNode: node,
    files: [],
    methodPositions: new Set(),
  });

test("the Found list orders kinds by number of finds, then by name", () => {
  const of = buildFoundList();
  const groups = of(
    [find("provider", "A", "a.js:1"), find("provider", "B", "b.js:2"), find("strategy", "HAND", "c.js:3")],
    [],
  );
  assert.deepEqual(
    groups.map(g => [g.kind, g.entries.length]),
    [
      ["provider", 2],
      ["strategy", 1],
    ],
  );
  const tied = of([find("strategy", "HAND", "c.js:3"), find("observer", "L", "d.js:4")], []);
  assert.deepEqual(
    tied.map(g => g.kind),
    ["observer", "strategy"],
  );
});

test("a circle stands once per kind, the largest, and not behind a sign", () => {
  const of = buildFoundList();
  const groups = of(
    [find("strategy", "HAND", "parts.jsx:614")],
    [
      circle("strategy", 10, 5, "4 of 4 functions stand behind the table HAND. One is taken by key in parts.jsx:614"),
      circle("strategy", 11, 9, "3 of 5 classes keep one contract"),
      circle("strategy", 12, 3, "2 of 3 classes keep one contract"),
    ],
  );
  assert.equal(groups.length, 1);
  assert.deepEqual(
    groups[0].entries.map(e => e.name),
    ["HAND", "Circle 11"],
  );
});

test("a find is listed without a circle, and the choice file stands first", () => {
  const of = buildFoundList();
  const groups = of([find("observer", "orderListeners", "parts.jsx:146")], []);
  assert.equal(groups[0].entries[0].name, "orderListeners");
  const files = source.indexOf("function foundFiles");
  assert.ok(source.indexOf("add(sign[2], sign[3])", files) > files, "the choice file is added");
  assert.ok(source.indexOf("add(sign[2], sign[3])", files) < source.indexOf("sign[6]", files), "the choice file stands before the parts");
});

test("a described sign is skipped by kind and by the same files", () => {
  const at = (needle, from) => source.indexOf(needle, from);
  const described = at("function isDescribedFind", 0);
  assert.ok(at("DT.lk.g[j][3] !== sign[0]", described) > described, "the kind must match");
  assert.ok(at("theirs.size == mine.size", described) > described, "the files must match as a set");
  assert.ok(at("if (isDescribedFind(sign, files)) continue;", 0) > described, "collectFoundData skips it");
});

test("the Found tab stands before the criteria tabs, with its panel", () => {
  const found = source.indexOf('data-t="found"'),
    logic = source.indexOf('data-t="logic"');
  assert.ok(found >= 0 && logic > found, "Found comes first");
  assert.ok(source.indexOf('<div id="found"', found) > found, "the Found panel exists");
});

test("the Found tab is absent without finds, and open by default with them", () => {
  const at = (needle, from) => source.indexOf(needle, from);
  const render = at("function renderFound", 0);
  assert.ok(at("tab.hidden = true", render) > render, "no finds: the tab is hidden");
  assert.ok(at('selectTab("found")', render) > render, "first render opens Found");
  assert.ok(at("foundDefaulted", render) > render, "only the first render opens it");
});

test("a find with more than six files shows five and the rest behind more", () => {
  const row = source.indexOf("function foundRow");
  assert.ok(source.indexOf("entry.files.length > 6 ? 5", row) > row, "five files stand");
  assert.ok(source.indexOf("analyzerText.more", row) > row, "the rest stand behind more");
  assert.ok(source.indexOf("entry.files.slice(shown.length)", row) > row, "the rest are the other files");
});

test("the Found rows carry the number of finds at the right", () => {
  const render = source.indexOf("function renderFound");
  assert.ok(source.indexOf("plural(g.entries.length, analyzerText.find)", render) > render, "the count stands in the heading");
  assert.ok(source.indexOf('`${analyzerText.found} ${formatNumber(total)}`', render) > render, "the tab carries the total");
});

test("a click on a find marks the circles holding its functions, a second click takes the mark away", () => {
  const at = (needle, from) => source.indexOf(needle, from);
  const click = at('element("found").onclick', 0);
  assert.ok(at("markedFind == entry.index", click) > click, "the same find toggles");
  assert.ok(at("marked = new Set()", click) > click, "the second click clears the mark");
  const mark = at("function markFind", 0);
  assert.ok(at("withNested(circles)", mark) > mark, "the mark stands on the circles on the screen");
  assert.ok(at("methodActionsByPosition.get(pos)", mark) > mark, "the mark follows the find's functions");
  const draw = at("function drawCircle", 0);
  assert.ok(at("if (marked.has(node))", draw) > draw, "a marked circle wears the ink ring");
});

test("a find opens the circle that carries its name, and the slider moves only for that", () => {
  const at = (needle, from) => source.indexOf(needle, from);
  const open = at("function openFindCircle", 0);
  assert.ok(at("if (target < 0 && entry.sign)", open) > open, "the search runs when there is no largest circle, -1 is truthy");
  const named = at("function namedCircle(entry)", 0);
  assert.ok(at("!q[2].includes(entry.place)", named) > named, "the circle is found by the sign's place");
  assert.ok(at("sliderForPieces(nodeCount - target)", open) > open, "the slider moves to the cut where the circle first appears");
  assert.ok(at("updateLevel();", open) < at("selected = target;", open), "the slider settles before the selection");
  assert.ok(at("revealBox();", open) > open, "the box is revealed as on a canvas click");
  assert.ok(at("entry.largestNode", open) > open, "a circle find opens its largest circle");
  assert.ok(at('if (target < 0) return;', open) > open, "no named circle: the slider stays");
  const click = at('element("found").onclick', 0);
  assert.ok(at("openFindCircle(entry);", click) < at("markFind(entry);", click), "the slider moves before the mark is laid");
});

test("the named circle with the most of its parts opens, among equal ones the smallest", () => {
  const start = source.indexOf("function namedCircle(entry)"),
    end = source.indexOf("\n  // open the circle that carries the name of the find", start);
  assert.ok(start >= 0 && end > start, "namedCircle is in analyzer.js");
  const model = { methodTreeEnd: 0 },
    nodeCount = 6,
    weight = [0, 0, 10, 4, 7, 2],
    patternOfNode = n =>
      n == 2
        ? [1, "strategy", "3 of 4 functions stand behind the table HAND, 3 of its 4 parts are here. src/x.js:1"]
        : n == 3
          ? [1, "strategy", "4 of 4 functions stand behind the table HAND, 4 of its 4 parts are here. src/x.js:1"]
          : n == 4
            ? [1, "strategy", "4 of 4 functions stand behind the table HAND, 4 of its 4 parts are here. src/x.js:1"]
            : n == 5
              ? [1, "observer", "4 of 4 functions stand behind the table HAND, 4 of its 4 parts are here. src/x.js:1"]
              : null;
  const namedCircle = eval(`(${source.slice(start, end)})`);
  assert.equal(namedCircle({ sign: ["strategy"], place: "src/x.js:1" }), 3, "the 4-of-4 circle, not the heavier 3-of-4; among 4-of-4 the smaller weight");
  assert.equal(namedCircle({ sign: ["strategy"], place: "src/y.js:1" }), -1, "no circle carries the place");
});

test("the slider value for a cut is the smallest whose pieces reach the cut", () => {
  const start = source.indexOf("function sliderForPieces(k)"),
    end = source.indexOf("\n  function activeNodes", start);
  assert.ok(start >= 0 && end > start, "sliderForPieces is in analyzer.js");
  const actionCount = 8796,
    piecesAt = p => Math.max(1, Math.round(Math.pow(actionCount, 1 - p / 100)));
  const sliderForPieces = eval(`(${source.slice(start, end)})`);
  for (const k of [1, 2, 5, 50, 134, 135, 1000, 8795]) {
    const v = sliderForPieces(k);
    assert.ok(piecesAt(v) <= k, `k=${k} is reached at slider ${v}`);
    assert.ok(v == 0 || piecesAt(v - 0.002) > k, `k=${k} is not reached two grid steps earlier at ${v}`);
  }
});

test("a find with no method of the data marks by its first file", () => {
  const at = (needle, from) => source.indexOf(needle, from);
  const collect = at("function collectFoundData", 0);
  assert.ok(at("if (!methodPositions.size)", collect) > collect, "the fallback runs when no owner marks");
  assert.ok(at("if (m[2] == sign[2]) methodPositions.add(pos)", collect) > collect, "the first file of the find stands in for its methods");
});

test("the groups of Found wear the green dots icon, as beside a found pattern in the box", () => {
  const css = fs.readFileSync(path.join(__dirname, "analyzer.css"), "utf8");
  assert.ok(css.includes(".az #found h2 .kind.analyzer"), "the Found heading has its own icon rule");
  assert.ok(css.includes(".az #found h2 .kind.analyzer {\n  color: var(--az-p);\n}"), "green is found by the analyzer");
});

test("the line above the circles counts the kinds of the Found tab, once each", () => {
  const at = (needle, from) => source.indexOf(needle, from);
  const stage = at("function drawStage", 0);
  assert.ok(at("foundKinds.has(q[1])", stage) > stage, "only kinds of the Found tab count");
  assert.ok(at("kinds.add(q[1])", stage) > stage, "a kind counts once, however many circles name it");
  assert.ok(at("count = kinds.size", stage) > stage, "the stage number is the number of kinds");
  assert.ok(at("plural(count, analyzerText.pattern)", stage) > stage, "the stage line uses that number");
  const render = at("function renderFound", 0);
  assert.ok(at("foundKinds = new Set(groups.map(g => g.kind))", render) > render, "the kinds come from the same list");
});

test("Made of does not draw a second line when it repeats the title", () => {
  const madeOf = source.indexOf('analyzerText.madeOf');
  assert.ok(madeOf >= 0, "Made of is in analyzer.js");
  assert.ok(source.indexOf('z.d === z.t', madeOf) > madeOf, "the description is drawn only when it differs from the title");
});
