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

test("a find inside a described design pattern of its kind is not new", () => {
  const start = source.indexOf("  const kindWord ="),
    text = source.slice(start, source.indexOf("  // the files of a named circle", start));
  const run = (kind, files, lk = { g: [["config", "", -1, "Pipes and Filters", 2]], fs: ["a", "b", "c", "d"], fd: { 0: [["one", [0, 1, 2]], ["two", [3]]] } }) =>
    new Function("DT", "kind", "files", `${text}\nreturn isDescribedFind([kind], files.map(path => ({ path })));`)({ lk }, kind, files);
  assert.equal(run("pipes_and_filters", ["a", "b", "c"]), true, "the same files");
  assert.equal(run("pipes_and_filters", ["a", "b"]), true, "the described one also holds its helpers");
  assert.equal(run("observer", ["a", "b"]), false, "another pattern inside it is new");
  assert.equal(run("pipes_and_filters", ["a", "x"]), false, "a file outside it");
  assert.equal(run("pipes_and_filters", ["a", "d"]), false, "it goes across two copies");
  assert.equal(run("pipes_and_filters", ["a"], null), false, "nothing is described");
  const loop = source.indexOf("if (isDescribedFind(sign, files)) continue;");
  assert.ok(loop > start, "collectFoundData skips the sign");
  assert.ok(source.indexOf("if (isDescribedFind([q[1]], files)) continue;", loop) > loop, "and the circle");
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
  const mark = at("function circlesOfFinds", 0);
  assert.ok(at("marked = circlesOfFinds([entry]);", 0) > 0, "a click marks the same circles the mouse lights");
  assert.ok(at("withNested(circles)", mark) > mark, "the mark stands on the circles on the screen");
  assert.ok(at("methodActionsByPosition.get(pos)", mark) > mark, "the mark follows the find's functions");
  const draw = at("function drawCircle", 0);
  assert.ok(at("if (marked.has(node) ||", draw) > draw, "a marked circle wears the ink ring");
});

test("a find opens the circle that carries its name, and the slider moves only for that", () => {
  const at = (needle, from) => source.indexOf(needle, from);
  const open = at("function openFindCircle", 0);
  assert.ok(at("if (target < 0 && entry.sign)", open) > open, "the search runs when there is no largest circle, -1 is truthy");
  const named = at("function namedCircle(entry)", 0);
  assert.ok(at("!q[2].includes(entry.place)", named) > named, "the circle is found by the sign's place");
  assert.ok(at("standAlone(target);", open) > open, "the slider moves to the cut where the circle first appears");
  const alone = at("function standAlone(n)", 0);
  assert.ok(at("updateLevel();", alone) < at("selected = n;", alone), "the slider settles before the selection");
  assert.ok(at("standAlone(+b.dataset.n);", 0) > 0, "a part of the box opens the same way");
  assert.ok(at("revealBox();", open) > open, "the box is revealed as on a canvas click");
  assert.ok(at("entry.largestNode", open) > open, "a circle find opens its largest circle");
  assert.ok(at("if (target < 0) return entry.sign && showFind(entry);", open) > open, "no named circle: the slider stays, the page of the find opens");
  const page = at("function showFind(entry)", 0);
  assert.ok(at("switchBox(", page) > page, "the page of a find has Now and Proposed too");
  const click = at('element("found").onclick', 0);
  assert.ok(at("openFindCircle(entry);", click) < at("markFind(entry);", click), "the slider moves before the mark is laid");
});

test("the named circle with the most of its parts opens, among equal ones the smallest", () => {
  const start = source.indexOf("function namedCircle(entry)"),
    end = source.indexOf("\n  // move the slider to the cut where this circle stands alone", start);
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

test("every opened circle is on the screen: the slider does not round past its cut", () => {
  const cut = (from, to) => source.slice(source.indexOf(from), source.indexOf(to, source.indexOf(from)));
  // the slider rounds its value to the step, as the browser does, at once when the step changes
  const slider = {
    value_: 33, step_: 0.5,
    get value() { return String(this.value_); },
    set value(v) { this.value_ = Math.round(v / this.step_) * this.step_; },
    set step(v) { this.step_ = +v; this.value = this.value_; },
  };
  const actionCount = 8796, nodeCount = 2 * actionCount - 1;
  const run = new Function("element", "actionCount", "nodeCount", `
    let selected = -1, circles = new Set();
    const parentOf = Array.from({ length: nodeCount }, (_, i) => (i == nodeCount - 1 ? -1 : nodeCount - 1));
    const piecesAt = p => Math.max(1, Math.round(Math.pow(actionCount, 1 - p / 100)));
    // a circle that appears with a merge is on the screen at that very cut
    const updateLevel = () => { circles = new Set([nodeCount - piecesAt(+element("z").value), nodeCount - 1]); };
    ${cut("function sliderForPieces(k)", "\n  function activeNodes")}
    ${cut("function standAlone(n)", "\n  element(")}
    return n => { standAlone(n); return selected; };`)(() => slider, actionCount, nodeCount);
  for (const pieces of [2, 21, 22, 23, 24, 133, 147, 900]) {
    slider.step = "0.5";
    assert.equal(run(nodeCount - pieces), nodeCount - pieces, `the circle of ${pieces} pieces is drawn`);
  }
});

test("a green circle without a whole pattern is in stripes, a named one and one around it are not", () => {
  const start = source.indexOf("const isPart = node =>") + "const isPart = ".length,
    code = source.slice(start, source.indexOf(";\n", start));
  // [found, repeated, outside, design patterns, patterns of files] of the circles 0 to 4
  const counts = [[9, 0, 1, 0, 0], [9, 0, 1, 0, 0], [9, 0, 1, 0, 0], [4, 0, 6, 0, 0], [0, 0, 0, 0, 0]],
    statusCounts = [0, 1, 2, 3, 4].map(i => counts.map(row => row[i]));
  const isPart = new Function("statusOrder", "statusCounts", "hasPattern", "nestedOf", `return ${code}`)(
    [3, 4, 0, 1, 2], statusCounts, node => node == 1, node => Object.assign([], { count: node == 2 ? 1 : 0 }));
  assert.deepEqual([0, 1, 2, 3, 4].map(isPart), [true, false, false, false, false],
    "a part; the pattern itself; around a whole pattern; mostly outside; empty");
  assert.ok(source.includes("if (top == 0 && isPart(node)) drawStripes(circle, radius);"), "the canvas draws the stripes");
  assert.ok(source.includes("analyzerText.partInStripes"), "the legend tells what they mean");
});

test("a find under the mouse lights its own circles, and no others", () => {
  const start = source.indexOf("function circlesOfFinds"),
    code = source.slice(start, source.indexOf("\n  }\n", start) + 5);
  // actions 0 to 3 of the methods 10, 11, 12 and 13; circles 4 = 0+1, 5 = 2+3, 6 = all, not on the screen
  const circlesOfFinds = new Function("withNested", "circles", "methodActionsByPosition", "parentOf", `${code}; return circlesOfFinds;`)(
    map => map, new Map([[4, {}], [5, {}]]), new Map([[10, [0]], [11, [1]], [12, [2]], [13, [3]]]), [4, 4, 5, 5, 6, 6, -1]);
  const find = (...methods) => ({ methodPositions: new Set(methods) });
  assert.deepEqual([...circlesOfFinds([find(10, 11)])], [4], "one find");
  assert.deepEqual([...circlesOfFinds([find(10), find(12)])], [4, 5], "a heading lights all its finds");
  assert.deepEqual([...circlesOfFinds([])], [], "nothing under the mouse");
  assert.ok(source.includes("pointed.size && !flight && !pointed.has(node) ? 0.2 : 1"), "the others step back");
  assert.ok(source.includes('e.pointerType == "mouse" && pointAtFinds'), "a finger has no hover");
});

test("a find whose parts all stand in one method gives its name to the circle of that method", () => {
  const start = source.indexOf("function findsInOneMethod"),
    code = source.slice(start, source.indexOf("\n  }\n", start) + 5),
    words = { kind: "module", found: "stand behind {name}", place: "It is built in {place}" },
    // actions 0 to 2 of method 0, joined into 4; action 3 of method 1
    run = (owners, described = 0) =>
      new Function("DT", "methodPlaces", "model", "parentOf", "statusCounts", `${code}; return findsInOneMethod();`)(
        { fg: [["module", "Shop", "src/shop.js", 7, 3, owners]], pj: { signs: [words] },
          m: [[0, "top level"], [0, "other"]], cls: [["shop", 0]], files: ["src/shop.js"] },
        () => new Map([["shop\ntop level\nsrc/shop.js", 0], ["shop\nother\nsrc/shop.js", 1]]),
        { actions: [[0], [0], [0], [1]], methodTreeEnd: 6 }, [4, 4, 5, 6, 5, 6, -1],
        [0, 1, 2, 3, 4].map(i => Array(7).fill(i == 3 ? described : 0)));
  const whole = run([[0, [0, 1, 2]]]);
  assert.deepEqual([...whole.keys()], [5], "the circle of the whole method");
  assert.equal(whole.get(5)[1], "module");
  assert.ok(whole.get(5)[2].includes("Shop, 3 of its 3 parts are here. It is built in src/shop.js:7"), whole.get(5)[2]);
  assert.equal(run([[0, [0, 1]]]).size, 0, "a part is missing");
  assert.equal(run([[0, [0, 1]], [1, [2]]]).size, 0, "the parts stand in two methods");
  assert.equal(run([[0, [0, 1, 2]]], 1).size, 0, "a described design pattern goes first");
});

test("a circle under the mouse lights the names of its finds, and no others", () => {
  const start = source.indexOf("function findsOfCircle"),
    code = source.slice(start, source.indexOf("\n  }\n", start) + 5);
  const findsOfCircle = new Function("actionsIn", "model", "foundFlat", `${code}; return findsOfCircle;`)(
    node => ({ 4: [0, 1], 5: [2], 6: [3] })[node], { actions: [[10], [11], [12], [13]] },
    [[10, 11], [12], [11, 12]].map(methods => ({ methodPositions: new Set(methods) })));
  assert.deepEqual(findsOfCircle(4), [0, 2], "every find with a function here");
  assert.deepEqual(findsOfCircle(6), [], "a circle without a find");
  assert.deepEqual(findsOfCircle(-1), [], "no circle under the mouse");
  const leave = source.indexOf("canvas.onpointerleave");
  assert.ok(source.indexOf("lightFinds(-1);", leave) > leave, "the light goes with the mouse");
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

function partOfFindWith(context) {
  const start = source.indexOf("function isPiece(n)"),
    end = source.indexOf("\n  // the circle that carries the find's name", start);
  assert.ok(start >= 0 && end > start, "partOfFind is in analyzer.js");
  const names = Object.keys(context),
    code = source.slice(start, end);
  return new Function(...names, `${code}; return partOfFind;`)(...names.map(name => context[name]));
}

function partContext(overrides = {}) {
  const node = 12,
    parentOf = [];
  parentOf[node] = -1;
  const weight = [];
  weight[node] = 4;
  const statusCounts = [0, 1, 2, 3, 4].map(() => Array(node + 1).fill(0));
  statusCounts[0][node] = weight[node];
  return {
    node,
    patternOfNode: () => null,
    isDescribed: () => false,
    describedStatus: () => 0,
    hasPattern: () => false,
    parentOf,
    actionsIn: () => [0, 1, 2, 3],
    model: { actions: [[0], [1], [2], [3]] },
    weight,
    statusCounts,
    DT: { pj: { share: 0.7 } },
    foundFlat: [],
    ...overrides,
  };
}

test("a nameless circle in the methods of one find is part of that find", () => {
  const entry = {
    sign: ["provider", "PageContext", "src/x.jsx", 1, 3, [], []],
    methodPositions: new Set([0, 1, 2]),
    partsAt: new Map([
      [0, [0, 1, 2]],
      [1, [1]],
      [2, [2]],
    ]),
  };
  const partOfFind = partOfFindWith(partContext({ foundFlat: [entry] })),
    result = partOfFind(12);
  assert.equal(result.entry, entry, "the find of the circle comes back");
  assert.equal(result.parts, 2, "a method that carries all parts proves no choice");
});

test("a red circle of one find keeps its old box", () => {
  const entry = { sign: ["provider", "A", "a.jsx", 1, 1, [], []], methodPositions: new Set([0, 1, 2]), partsAt: new Map() },
    statusCounts = [0, 1, 2, 3, 4].map(() => Array(13).fill(0));
  statusCounts[2][12] = 4;
  const partOfFind = partOfFindWith(partContext({ foundFlat: [entry], statusCounts }));
  assert.equal(partOfFind(12), null, "only a green circle gets the part box");
});

test("logic of two finds is a part of one of them", () => {
  const one = { sign: ["provider", "A", "a.jsx", 1, 1, [], []], methodPositions: new Set([0, 1, 2]), partsAt: new Map() },
    two = { sign: ["provider", "B", "b.jsx", 1, 1, [], []], methodPositions: new Set([0, 1, 2]), partsAt: new Map() };
  one.methodPositions.delete(0);
  const partOfFind = partOfFindWith(partContext({ foundFlat: [one, two] })),
    result = partOfFind(12);
  assert.equal(result?.entry, two, "the find that holds more of the circle is named");
  const box = source.indexOf("function patternBox");
  assert.ok(source.indexOf("if (part) return partBox(part);", box) > box, "the old box follows when there is no part");
  assert.ok(source.indexOf("analyzerText.noPatternYet", box) > box, "No pattern yet stays");
});

test("a circle with a pattern among other logic shows that pattern and how much of the circle it is", () => {
  const from = source.indexOf("  const patternsInside ="),
    code = source.slice(from, source.indexOf("  function patternBox(n)", from));
  const boxOf = (below, patterns = {}) =>
    new Function(
      "model", "patternOfNode", "partOfFind", "patternsBelow", "isAlike", "insideLimit", "isDescribed", "options", "icon",
      "patternTitle", "patternName", "nodeInfo", "escapeHtml", "formatNumber", "weight", "analyzerText", "patternBox",
      `${code}; return n => { const inside = patternsInside(n); return inside.length ? insideBox(n, inside) : ""; };`,
    )(
      { methodTreeEnd: 10 }, n => patterns[n] || null, n => (n == 30 ? {} : null), () => below, n => n == 14, 14, () => false, {}, "",
      n => "P" + n, x => x, n => ({ t: "T" + n }), x => x, String, { 20: 200, 11: 106, 12: 20, 14: 50 },
      {
        patternsInside: "Patterns inside", oneInside: share => `takes ${share} %`, manyInside: share => `take ${share} %`,
        showWholePattern: "Show the whole pattern",
      },
      n => `<div class="pt">box ${n}</div>`,
    );
  assert.equal(
    boxOf([11, 14])(20),
    '<div class="pt">box 11<p>takes 53 %</p><button data-n="11">Show the whole pattern</button></div>',
    "one pattern: its own box; a likeness without a contract does not count",
  );
  const many = boxOf([11, 12])(20);
  assert.ok(many.includes("take 63 %") && many.includes('data-n="11"') && many.includes('data-n="12"'), many);
  assert.equal(boxOf([14])(20), "", "only a likeness inside");
  assert.equal(boxOf([11], { 20: [1, "strategy"] })(20), "", "the circle is a pattern itself");
  assert.equal(boxOf([11])(30), "", "a part of a find has a box of its own");
  assert.equal(boxOf([11])(5), "", "one function");
});

test("a circle inside a described pattern keeps its box", () => {
  const entry = { sign: ["provider", "A", "a.jsx", 1, 1, [], []], methodPositions: new Set([0, 1, 2]), partsAt: new Map() };
  const inside = partContext({
      parentOf: (() => {
        const parentOf = [];
        parentOf[12] = 20;
        parentOf[20] = -1;
        return parentOf;
      })(),
      patternOfNode: n => (n == 20 ? [1, "provider", "described", "", [], "described", 0] : null),
      hasPattern: n => n == 20,
      isDescribed: n => n == 20,
      describedStatus: n => (n == 20 ? 3 : 0),
      foundFlat: [entry],
    }),
    own = partContext({
      patternOfNode: () => [1, "provider", "described", "", [], "described", 0],
      isDescribed: () => true,
      foundFlat: [entry],
    });
  assert.equal(partOfFindWith(inside)(12), null, "a part inside a described pattern keeps its old box");
  assert.equal(partOfFindWith(own)(12), null, "a described circle keeps its old box");
});

test("below the share of the circle stays without a pattern", () => {
  const entry = { sign: ["provider", "A", "a.jsx", 1, 1, [], []], methodPositions: new Set([0, 1]), partsAt: new Map() };
  const partOfFind = partOfFindWith(partContext({ foundFlat: [entry] })),
    result = partOfFind(12);
  assert.equal(result, null, "two of four actions are below the share");
  const box = source.indexOf("function patternBox");
  assert.ok(source.indexOf("if (!pattern)", box) > box, "the old No pattern yet branch stays");
  assert.ok(source.indexOf("analyzerText.noPatternYet", box) > box, "No pattern yet stays");
});

test("the part box is green, names the find and has the whole pattern button", () => {
  const box = source.indexOf("function partBox");
  assert.ok(source.indexOf("analyzerText.notDescribed", box) > box, "the box says the analyzer found it");
  assert.ok(source.indexOf("analyzerText.partOf", box) > box, "the box says Part of");
  assert.ok(source.indexOf("googleLink(patternName(entry.kind))", box) > box, "the pattern name is a link as today");
  assert.ok(source.indexOf("model.patternDescriptions[entry.kind]", box) > box, "the description of the find stands");
  assert.ok(source.indexOf("analyzerText.partHere", box) > box, "the parts of the find are counted");
  assert.ok(source.indexOf("namedCircle(entry) >= 0", box) > box, "no named circle: no button");
  assert.ok(source.indexOf("data-find-open", box) > box, "the button is a real button");
  assert.ok(source.indexOf("analyzerText.showWholePattern", box) > box, "the button says Show the whole pattern");
});

test("the whole pattern button opens the biggest named circle through the Found list path", () => {
  const handler = source.indexOf('element("a").addEventListener', 0),
    open = source.indexOf("function openFound", 0);
  assert.ok(source.indexOf('closest("[data-find-open]")', handler) > handler, "the box button is handled");
  assert.ok(source.indexOf("openFound(entry)", handler) > handler, "the box button uses the shared opening");
  assert.ok(source.indexOf("openFindCircle(entry);", open) > open, "the slider moves to the named circle");
  assert.ok(source.indexOf("markFind(entry);", open) > open, "the find is marked");
  assert.ok(source.indexOf("aria-pressed", open) > open, "the row of the list becomes pressed");
  assert.equal(source.split("openFindCircle(entry);").length, 2, "one opening path");
});

test("a part with no named circle has no switch and takes roles from the find's parts", () => {
  const proposed = source.indexOf("function proposedFiles", 0),
    roles = source.indexOf("function rolesToday", 0),
    files = source.indexOf("function filesBox", 0);
  assert.ok(source.indexOf("return named >= 0 ? proposedFiles(named) : null;", proposed) > proposed, "no named circle: no proposed files");
  assert.ok(source.indexOf("foundFiles(part.entry.sign)", roles) > roles, "roles come from the find's own parts");
  assert.ok(source.indexOf("if (!rows && !blocks)", files) > files, "without rows or blocks no switch is drawn");
});

test("roles stand beside the files of a part", () => {
  const files = source.indexOf("function filesBox", 0),
    foundFiles = source.indexOf("function foundFiles", 0),
    roles = source.indexOf("function rolesToday", 0),
    tree = source.indexOf("function fileTree", 0);
  assert.ok(source.indexOf("treeNow(found, rolesToday(n, found), ", files) > files, "the files tree asks for the roles");
  assert.ok(source.indexOf("roleMark([...places.keys()])", tree) > tree, "the role stands beside the file");
  assert.ok(source.indexOf("sign[6]", foundFiles) > foundFiles, "the parts of the find are read");
  assert.ok(source.indexOf("roleMap.set(path, words[row.role])", foundFiles) > foundFiles, "the role dictionary gives the word");
  assert.ok(source.indexOf("foundFiles(part.entry.sign)", roles) > roles, "a part without a named circle takes the roles of its find");
});

test("the part box words are entries of analyzerText", () => {
  assert.ok(source.includes('partOf: "Part of "'), "Part of is a word of analyzerText");
  assert.ok(source.includes("partHere:"), "the parts line is a word of analyzerText");
  assert.ok(source.includes('showWholePattern: "Show the whole pattern"'), "Show the whole pattern is a word of analyzerText");
});

test("a circle of one function that is a pattern, or a part of one, has its box and its files, now and proposed", () => {
  const at = (needle, from) => source.indexOf(needle, from),
    leaf = at("const box = patternBox(node);", 0),
    group = at("} else {", leaf);
  assert.ok(leaf > 0 && at("col(filesBox(node, files))", leaf) < group, "the files stand beside the actions");
  const box = at("function patternBox(n)", 0);
  assert.ok(at("partOfFind(n)", box) < at("!wholeFinds.has(n)", box), "a part is asked for before the plain function is left out");
  assert.ok(at("part.piece ? analyzerText.pieceHere", 0) > 0, "less than one function counts no parts");
});

function fillRoles() {
  const start = source.indexOf("const fillRoles = "),
    end = source.indexOf("\n  // { path: role }", start);
  assert.ok(start >= 0 && end > start, "fillRoles is in analyzer.js");
  return eval(source.slice(start, end) + "; fillRoles");
}

test("the only role seen in a part of a described pattern is the role of all its files", () => {
  const fill = fillRoles(),
    words = { choice: "Context", contract: "Strategy", variant: "ConcreteStrategy" };
  const roles = fill(new Map([["json.py", "ConcreteStrategy"], ["base.py", "Strategy"]]), ["json.py", "css.py", "base.py", "parts.py"], words, [["json.py", "css.py"], ["parts.py", "words.py"]]);
  assert.deepEqual([...roles], [["json.py", "ConcreteStrategy"], ["base.py", "Strategy"], ["css.py", "ConcreteStrategy"]]);
  // two roles in one part prove nothing about the third file
  assert.equal(fill(new Map([["a", "Strategy"], ["b", "ConcreteStrategy"]]), ["a", "b", "c"], words, [["a", "b", "c"]]).has("c"), false);
});

test("a pattern with one participant gives its name to every file", () => {
  assert.deepEqual([...fillRoles()(new Map(), ["a.php", "b.php"], { variant: "Repository" }, [])], [["a.php", "Repository"], ["b.php", "Repository"]]);
  assert.equal(fillRoles()(new Map(), ["a.php"], undefined, []).size, 0);
});

test("a design pattern without a circle of its own shows its files, one with a circle opens it", () => {
  const start = source.indexOf("  function showFilesOnly(name, noCircle"),
    text = source.slice(start, source.indexOf("  // open the circle of a design pattern", start));
  const run = (name, noCircle) => {
    const panel = { dataset: { n: "3" }, classList: { add: word => (panel.opened = word) }, innerHTML: "" },
      DT = {
        files: ["a.py"],
        cls: [["A", 0]],
        m: [[0]],
        lk: {
          g: [["pictures", "Our pictures", 0, "Custom", 2], ["code", "Our code", 0, "Proxy", 1]],
          fs: ["img/one.svg", "img/two.svg", "a.py"],
          fd: { 0: [["one", [0]], ["two", [1]]], 1: [["", [2]]] },
        },
      };
    const shown = new Function(
      "DT", "panel", "name", "noCircle",
      `const customMark = "Custom"; let selected = 5, pinned = 5, flightTarget = 0; const icon = "", options = { iconOf: () => "" }, model = { methods: [["A", "m", "a.py"]], actions: [[0], [0]] };
      const analyzerText = { file: "file", action: "action", noCode: "no code", noCircle: (actions, files) => "only " + actions + " in " + files };
      const element = () => panel, escapeHtml = x => x, googleLink = x => x, plural = (n, word) => n + " " + word, describedBox = p => p[5] + "," + p[6], requestDraw = () => {};
      const writtenRoles = () => new Map(), fileTree = found => [...found.keys()].join(" ");
      ${text}
      return showFilesOnly(name, noCircle);`,
    )(DT, panel, name, noCircle);
    return [shown, panel];
  };
  const [shown, panel] = run("pictures");
  assert.equal(shown, true);
  assert.equal(panel.opened, "open");
  assert.ok(panel.innerHTML.includes("img/one.svg img/two.svg") && panel.innerHTML.includes("pictures,2"));
  assert.ok(panel.innerHTML.includes("no code"));
  assert.equal(run("code")[0], false, "its circle is opened");
  assert.equal(run("unknown")[0], false);
  // its logic lies in the circle of another pattern: the page of its own, never the other one
  const [own, page] = run("code", true);
  assert.equal(own, true);
  assert.ok(page.innerHTML.includes("code,1") && page.innerHTML.includes("only 2 action in 1 file") && !page.innerHTML.includes("no code"));
  assert.ok(source.includes("if (target < 0) return void showFilesOnly(name, true);"));
});

test("a circle inside a described pattern is a part of the nearest design pattern, one around it is not", () => {
  const start = source.indexOf("  let ownerOfFile = null;"),
    text = source.slice(start, source.indexOf("  function describedPartBox(", start));
  // files a and b are of the pattern step, step stands in the design pattern pages; file c is of nobody
  const run = (files, { inside = [], pattern = null } = {}) =>
    new Function(
      "files", "inside", "pattern",
      `const DT = { pj: { share: 0.6 }, files: ["a", "b", "c"], cls: [["A", 0], ["B", 1], ["C", 2]],
        lk: { c: [1, 1, -1], g: [["pages", "", -1, "Proxy", 1], ["step", "", 0, "", 0]] } };
      const model = { methods: files.map(f => ["C", "m", f]), actions: files.map((_, i) => [i]) }, weight = [files.length];
      const actionsIn = () => files.map((_, i) => i), isDescribed = () => !!pattern?.[5], partOfFind = () => null;
      const patternsBelow = () => inside.map((_, i) => i + 1), patternOfNode = n => (n ? { 5: inside[n - 1] } : pattern);
      ${text}
      const got = partOfDescribed(0);
      return got && [got.group[0], got.share];`,
    )(files, inside, pattern);
  assert.deepEqual(run(["a", "a", "b"]), ["pages", 100]);
  assert.deepEqual(run(["a", "a", "b", "c"]), ["pages", 75], "the share is told");
  assert.equal(run(["a", "c", "c"]), null, "most of it is of nobody");
  assert.equal(run(["a", "b"], { inside: ["pages", "step"] }), null, "the circle holds the whole pattern");
  assert.equal(run(["a", "b"], { pattern: { 0: 1, 5: "pages" } }), null, "it bears the name itself");
  assert.deepEqual(run(["a", "b"], { pattern: [2, "strategy"] }), ["pages", 100], "a mere likeness gives way");
  assert.equal(run(["a", "b"], { pattern: [1, "strategy"] }), null, "a find of the analyzer stays a find");
});

test("a language button opens its own page, a language the project lacks does nothing", () => {
  const row = source.slice(source.indexOf('element("langs").innerHTML'), source.indexOf('element("adds").onclick')),
    page = {},
    render = (languages, language = "py") =>
      new Function("element", "DT", "languages", "language", "isReadySet", "plural", "analyzerText", "escapeHtml", row.replace(/\n  }\n\s*$/, "\n"))(
        () => page, { langs: { py: "Python", js: "JavaScript", go: "Go" } }, languages, language, () => true, (n, a) => `${n} ${a}s`,
        { file: "file", noFilesOf: "The project has no {language} files" }, String) || page.innerHTML.split("</button>");
  const [py, js, go] = render({ py: { files: 5 }, js: { missing: "install node" } });
  assert.match(py, /aria-pressed="true".*title="Python: 5 files"/);
  assert.ok(!py.includes("aria-disabled"));
  assert.match(js, /aria-disabled="true".*title="JavaScript: install node"/);
  assert.match(go, /aria-disabled="true".*title="Go: The project has no Go files"/);
  assert.ok(source.includes(`closest('[data-l]:not([aria-disabled="true"])')`), "a grey button is not pressed");
  assert.ok(source.includes("return options.openLanguage(b.dataset.l)"), "another language is another page");
});

test("the hint of a green bar names every found pattern with its proof, and the size of the bar", () => {
  const start = source.indexOf("function hintHtml("),
    end = source.indexOf("\n  function pointAtHint", start);
  assert.ok(start >= 0 && end > start, "hintHtml is in analyzer.js");
  const words = source.slice(source.indexOf("  shareOf: ("), source.indexOf('  exactSign: "')),
    analyzerText = {
      ...eval(`({${words}})`),
      exactSign: "Exact sign: ",
      byLikeness: "By likeness: ",
      more: "more",
      noneHere: "Nothing of this colour here.",
      statusHints: { 0: "Found", 4: "Yours" },
    };
  const partsAt = new Map([
      [0, [0]],
      [1, [1]],
      [2, [0, 1]],
    ]),
    one = { kind: "specification", name: "detect_call", sign: ["specification", "", "", 1, 2], partsAt },
    other = { kind: "gateway", name: "<Api>", description: "talks to a system" };
  const partsStart = source.indexOf("  function partsHere("),
    partsHere = source.slice(partsStart, source.indexOf("\n  function partOfFind", partsStart));
  const make = (foundFlat, methods = [0, 1]) =>
    new Function(
      ...["statusCounts", "weight", "nodeCount", "foundFlat", "findsOfCircle", "DT", "analyzerText"],
      ...["hintLimit", "patternName", "escapeHtml", "formatNumber", "isPiece", "actionsIn", "model"],
      `${partsHere}; ${source.slice(start, end)}; return hintHtml;`,
    )(
      { 0: [7, 0], 4: [93, 200] },
      [100, 200],
      2,
      foundFlat,
      () => foundFlat.map((_, i) => i),
      { pj: { signs: [{ kind: "specification", say: "collects the answers" }] } },
      analyzerText,
      3,
      kind => kind,
      text => text.replace(/</g, "&lt;"),
      String,
      () => false,
      () => [...methods.keys()],
      { actions: methods.map(method => [method]) },
    );
  const hint = make([one, other]);
  assert.match(hint(0, 0), /2 of 2 parts of the specification pattern are here: detect_call<\/b><br>Exact sign: collects the answers\./);
  assert.match(hint(0, 0), /gateway: &lt;Api><\/b><br>By likeness: talks to a system\./);
  assert.match(hint(0, 0), /7 % of this circle: 7 of 100 actions/);
  assert.match(hint(4, 1), /100 % of the project: 200 of 200 actions/);
  assert.doesNotMatch(hint(4, 0), /detect_call/, "only green names the finds");
  assert.equal(hint(0, 1), "<p>Nothing of this colour here.</p>");
  assert.match(make([one], [1])(0, 0), /1 of 2 parts of the specification pattern/);
  assert.match(make([one], [2])(0, 0), /the place that uses the parts/);
  const single = { ...one, sign: ["registry", "", "", 1, 1], partsAt: new Map([[5, [0]]]) };
  assert.match(make([single], [5])(0, 0), /The whole specification pattern is here/);
  const whole = { ...one, partsAt: new Map([[5, [0, 1]]]) };
  assert.match(make([whole], [5])(0, 0), /2 of 2 parts/, "one function is the whole pattern");
  assert.match(make([one, one, one, one, one])(0, 0), /<p>2 more<\/p>/);
});

test("the button Proposed adds the second tree and takes it away again", () => {
  const box = source.slice(source.indexOf("function switchBox("), source.indexOf("function layTrees("));
  assert.ok(source.includes("showProposed = !!files.dataset.proposed && !showProposed;"), "pressed again it lets go");
  assert.ok(box.includes("if (!showProposed) return") && box.includes("${now}</div><div class=\"next\">"), "both trees stand together");
  assert.ok(source.includes("return fileTree(new Map(rows.map("), "the proposed tree is drawn by the code of the tree of today");
});

test("a green circle never says No pattern yet", () => {
  const box = source.slice(source.indexOf("function patternBox("), source.indexOf("analyzerText.noPatternYet", source.indexOf("function patternBox("))),
    part = source.slice(source.indexOf("function partOfFind("), source.indexOf("parts: partsHere(answer"));
  assert.ok(box.includes("isGreen(n)"), "a piece without a find of its own names the pattern it joins");
  assert.ok(part.includes("== entry.kind) count += total") && !part.includes("if (answer) return null"), "of two finds one is chosen");
});

test("the columns beside the files slide into bars and back", () => {
  const slide = source.slice(source.indexOf("function slideColumns("), source.indexOf("Promise.allSettled(moves"));
  assert.ok(source.includes("slideColumns(() => (shownFind ? showFind(shownFind) : showPanel()));"), "the button starts the slide");
  assert.ok(slide.includes("prefers-reduced-motion: reduce"), "who wants no motion gets the end at once");
  assert.ok(slide.includes("width: `${one.width}px`") && slide.includes("translateX("), "a column travels and changes its width");
});
