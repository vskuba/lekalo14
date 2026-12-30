"use strict";
// node --test signs/strategy/js_test.js
const test = require("node:test"),
  assert = require("node:assert"),
  fs = require("fs"),
  os = require("os"),
  path = require("path"),
  { scan } = require("../../js/scan_js.js");

function facts(files) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "scan-js-"));
  try {
    for (const [name, text] of Object.entries(files)) {
      fs.mkdirSync(path.dirname(path.join(root, name)), { recursive: true });
      fs.writeFileSync(path.join(root, name), text);
    }
    const got = scan(root, ["."]);
    return { ...got, at: Object.fromEntries(got.records.map(r => [r.name, r])) };
  } finally {
    fs.rmSync(root, { recursive: true });
  }
}

function signGroups(files) {
  const got = facts(files);
  // a part is a [name, file] pair; a bare name takes the file of its own record, as strategy parts do
  return got.records.flatMap(r => (r.groups || []).map(g => ({ ...g, owner: r.name, parts: g.parts.map(p => (Array.isArray(p) ? p : [p, r.file])) })));
}

test("a table of parts called by key is a strategy", () => {
  const parts = "function one(x) { return x; }\nfunction two(x) { return x; }\nclass Three { constructor(x) { this.x = x; } }\n";
  const expected = [["strategy", "a.TABLE", [["a.Three", "a.js"], ["a.one", "a.js"], ["a.two", "a.js"]]]];
  for (const text of [
    parts + "const TABLE = { a: one, b: two, c: Three };\nfunction run(k, x) { return TABLE[k](x); }",
    parts + "const TABLE = { a: one, b: two, c: Three };\nfunction run(k, x) { return new TABLE[k](x); }",
    parts + "const TABLE = { a: one, b: two, c: Three };\nfunction run(k, x) { return TABLE.get(k)(x); }",
    parts + "const TABLE = new Map([['a', one], ['b', two], ['c', Three]]);\nfunction run(k, x) { return TABLE.get(k)(x); }",
    parts + "const TABLE = new Map();\nTABLE.set('a', one);\nTABLE.set('b', two);\nTABLE.set('c', Three);\nfunction run(k, x) { return TABLE.get(k)(x); }",
    parts + "const TABLE = {};\nTABLE.a = one;\nTABLE.b = two;\nTABLE.c = Three;\nfunction run(k, x) { return TABLE[k](x); }",
    parts + "const TABLE = Object.freeze({ a: one, b: two, c: Three });\nfunction run(k, x) { return TABLE[k](x); }",
  ]) {
    const got = signGroups({ "a.js": text });
    assert.deepEqual(got.map(g => [g.kind, g.name, g.parts]), expected, text);
  }
  const got = signGroups({ "a.ts": parts + "const TABLE = { a: one, b: two, c: Three } as const;\nfunction run(k: string, x: unknown) { return TABLE[k](x); }" });
  assert.deepEqual(got.map(g => [g.kind, g.name, g.parts]), [["strategy", "a.TABLE", [["a.Three", "a.ts"], ["a.one", "a.ts"], ["a.two", "a.ts"]]]]);
});

test("not a strategy: a fixed key, no call, too few parts, a foreign part, a component table", () => {
  const parts = "function one(x) { return x; }\nfunction two(x) { return x; }\nclass Three {}\n";
  for (const text of [
    parts + "const TABLE = { a: one, b: two, c: Three };\nfunction run(x) { return TABLE['a'](x); }",
    parts + "const TABLE = { a: one, b: two, c: Three };\nfunction run(k, x) { return TABLE[k]; }",
    parts + "const TABLE = { a: one, b: two, c: one };\nfunction run(k, x) { return TABLE[k](x); }",
    parts + "const TABLE = { a: one, b: two, c: Math.max };\nfunction run(k, x) { return TABLE[k](x); }",
    parts + "const TABLE = { a: one, b: two, c: Three };\nfunction run(k) { return <Route component={TABLE[k]} />; }",
    parts + "const TABLE = { a: 'One', b: 'Two', c: 'Three' };\nfunction run(k) { return TABLE[k]; }",
  ])
    assert.deepEqual(signGroups({ "a.js": text }), [], text);
});

test("a table inside an IIFE is a strategy, its parts are the functions of that IIFE", () => {
  const text = [
    "window.Kit = (function () {",
    " function drawSquare(x) { return x; }",
    " function drawCircle(x) { return x; }",
    " function drawTriangle(x) { return x; }",
    " const DRAW = { square: drawSquare, circle: drawCircle, triangle: drawTriangle };",
    " return function draw(kind, x) { return DRAW[kind](x); };",
    "})();",
  ].join("\n");
  const got = signGroups({ "a.js": text });
  assert.deepEqual(got.map(g => [g.kind, g.name, g.parts]), [
    ["strategy", "a.Kit.DRAW", [["a.Kit.drawCircle", "a.js"], ["a.Kit.drawSquare", "a.js"], ["a.Kit.drawTriangle", "a.js"]]],
  ]);
});

test("a table in a named function, called from a nested function, is a strategy", () => {
  const text = [
    "function makeKit() {",
    " function drawSquare(x) { return x; }",
    " function drawCircle(x) { return x; }",
    " function drawTriangle(x) { return x; }",
    " const DRAW = new Map([['square', drawSquare], ['circle', drawCircle], ['triangle', drawTriangle]]);",
    " function run(kind, x) { return DRAW.get(kind)(x); }",
    " return run;",
    "}",
  ].join("\n");
  const got = signGroups({ "a.js": text });
  assert.deepEqual(got.map(g => [g.kind, g.name, g.parts]), [
    ["strategy", "a.makeKit.DRAW", [["a.makeKit.drawCircle", "a.js"], ["a.makeKit.drawSquare", "a.js"], ["a.makeKit.drawTriangle", "a.js"]]],
  ]);
});

test("an inner table hides the outer one of the same name, and two functions give two groups", () => {
  const text = [
    "function drawA(x) { return x; }",
    "function drawB(x) { return x; }",
    "function drawC(x) { return x; }",
    "const DRAW = { a: drawA, b: drawB, c: drawC };",
    "function runOuter(kind, x) { return DRAW[kind](x); }",
    "function inner(kind, x) {",
    " function hideOne(x) { return x; }",
    " function hideTwo(x) { return x; }",
    " function hideThree(x) { return x; }",
    " const DRAW = { a: hideOne, b: hideTwo, c: hideThree };",
    " return DRAW[kind](x);",
    "}",
  ].join("\n");
  const got = signGroups({ "a.js": text });
  assert.deepEqual(got.map(g => [g.kind, g.name, g.parts]).sort((x, y) => x[1].localeCompare(y[1])), [
    ["strategy", "a.DRAW", [["a.drawA", "a.js"], ["a.drawB", "a.js"], ["a.drawC", "a.js"]]],
    ["strategy", "a.inner.DRAW", [["a.inner.hideOne", "a.js"], ["a.inner.hideThree", "a.js"], ["a.inner.hideTwo", "a.js"]]],
  ]);
});

test("not a strategy inside a function: a table hidden by a short one, a fixed key", () => {
  const parts = "function drawA(x) { return x; }\nfunction drawB(x) { return x; }\nfunction drawC(x) { return x; }\n";
  for (const text of [
    parts + "const DRAW = { a: drawA, b: drawB, c: drawC };\nfunction inner(kind, x) { const DRAW = { a: drawA, b: drawB }; return DRAW[kind](x); }",
    "function makeKit() {\n function drawSquare(x) { return x; }\n function drawCircle(x) { return x; }\n function drawTriangle(x) { return x; }\n const DRAW = { square: drawSquare, circle: drawCircle, triangle: drawTriangle };\n return function draw(x) { return DRAW['square'](x); };\n}",
  ]) {
    assert.deepEqual(signGroups({ "a.js": text }), [], text);
  }
});

test("an open table built inside a function, from arrow functions made there, is a strategy", () => {
  const text = [
    "function makeKit() {",
    " const drawSquare = x => x;",
    " const drawCircle = x => x;",
    " const drawTriangle = x => x;",
    " const DRAW = {};",
    " DRAW.square = drawSquare;",
    " DRAW.circle = drawCircle;",
    " DRAW.triangle = drawTriangle;",
    " return function draw(kind, x) { return DRAW[kind](x); };",
    "}",
  ].join("\n");
  const got = signGroups({ "a.js": text });
  assert.deepEqual(got.map(g => [g.kind, g.name, g.parts]), [
    ["strategy", "a.makeKit.DRAW", [["a.makeKit.drawCircle", "a.js"], ["a.makeKit.drawSquare", "a.js"], ["a.makeKit.drawTriangle", "a.js"]]],
  ]);
});
