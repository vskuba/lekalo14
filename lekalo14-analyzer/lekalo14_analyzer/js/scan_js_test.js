"use strict";
// node --test js/scan_js_test.js
const test = require("node:test"),
  assert = require("node:assert"),
  fs = require("fs"),
  os = require("os"),
  path = require("path"),
  { scan } = require("./scan_js.js");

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
const found = (text, name = "a.js", method = "f") => ({ ...facts({ [name]: text }).at.a.crit[method] });

test("a function that gives this its methods is a class", () => {
  const { at } = facts({
    "page.js":
      "const Page = function () {\n const b = element(by.css('x'));\n this.open = function () { b.click(); };\n};\nmodule.exports = new Page();",
  });
  assert.equal(at["page.Page"].kind, "class");
  assert.deepEqual(Object.keys(at["page.Page"].methods).sort(), ["constructor", "open"]);
  assert.deepEqual({ ...at["page.Page"].crit.open }, { ui: 1 });
});
test("a class with a constructor, a parent from another file and a field that is a function", () => {
  const { at } = facts({
    "base.js": "class Base { run() { return 1; } }\nmodule.exports = Base;",
    "one.js":
      "const Base = require('./base');\nclass One extends Base {\n constructor() { super(); this.x = 1; }\n go = () => { this.x = 2; };\n}",
  });
  assert.deepEqual(at["one.One"].ext, ["base.Base"]);
  assert.deepEqual({ ...at["one.One"].crit.go }, { state: 1 });
  assert.equal(at["one.One"].uses["base.Base"], 1);
});
test("a test is a function with the name of its title", () => {
  const { at } = facts({
    "a.spec.js": "describe('all', () => {\n beforeAll(() => { if (a) b(); });\n it('Log in', async () => { await go(); });\n});",
  });
  assert.deepEqual({ ...at.a_spec.crit["Log in"] }, { async: 2 });
  assert.deepEqual({ ...at.a_spec.crit.beforeAll }, { if: 1 });
  assert.equal(at.a_spec.crit["top level"].closure, 1);
});
test("decisions", () => {
  assert.deepEqual(found("function f(a = 1) { if (!a) throw new Error('x'); return a ?? (a && b ? 1 : 2); }"), {
    coalesce: 2,
    guard: 1,
    throw: 1,
    new: 1,
    ternary: 1,
    logic: 1,
  });
});
test("a call counts for a library only when the library is loaded", () => {
  assert.deepEqual(found("function f() { map1.get('x'); }"), {});
  assert.deepEqual(found("const axios = require('axios');\nfunction f() { axios.get('x'); }"), { remote: 1 });
  assert.deepEqual(found("import fs from 'fs';\nfunction f() { fs.readFileSync('x'); }"), { file: 1 });
});
test("the line of a call in a chain is the line of its name", () => {
  const { at } = facts({
    "a.js": "const x = require('superagent');\nfunction f() {\n return x\n  .post('u')\n  .then(r => r);\n}",
  });
  assert.deepEqual(at.a.hits.f, [
    ["async", 5],
    ["remote", 4],
    ["closure", 5],
  ]);
});
test("React and TypeScript are read", () => {
  assert.deepEqual(found("export function f() { const [a] = useState(0); return <b onClick={go}>{a && <i/>}</b>; }", "a.jsx"), {
    hook: 1,
    click: 1,
    view: 1,
    logic: 1,
  });
  assert.deepEqual(found("export function f(a: unknown) { return a as string; }", "a.ts"), { typed: 1 });
});
test("parameters are counted, a broken file is named and stops nothing", () => {
  const got = facts({ "a.js": "const f = ({ a, b }, c) => c + 1;", "b.js": "function (" });
  assert.equal(got.at.a.params.f, 2);
  assert.equal(got.bad.length, 1);
  assert.match(got.bad[0], /^b\.js/);
});
test("a built file with long lines is left out, a hand file at 110 is kept", () => {
  const got = facts({
    "hand.js": "function f() { return 1; }\n",
    "built.js": `function f() { return '${"x".repeat(160)}'; }`,
    "edge.js": "//" + "x".repeat(108),
  });
  assert.equal(got.files, 2);
  assert.deepEqual(Object.keys(got.at).sort(), ["edge", "hand"]);
});

test("the built measure is JavaScript only: long .ts, .tsx and .jsx stay, long .mjs and .cjs go", () => {
  const long = `function f() { return '${"x".repeat(160)}'; }`;
  const got = facts({
    "handts.ts": long,
    "handtsx.tsx": long,
    "handjsx.jsx": long,
    "built.mjs": long,
    "built.cjs": long,
    "hand.js": "function f() { return 1; }\n",
  });
  assert.equal(got.files, 4);
  assert.deepEqual(Object.keys(got.at).sort(), ["hand", "handjsx", "handts", "handtsx"]);
});

test("files that load each other are linked, libraries stay outside", () => {
  const { at } = facts({
    "x/a.js": "const { go } = require('../y');\nconst l = require('lodash');\nfunction f() { go(l); }",
    "y/index.js": "exports.go = function () { return 1 + 2; };",
  });
  assert.deepEqual(Object.keys(at["x.a"].uses).sort(), ["lodash.l", "y.index"]);
});

function signGroups(files) {
  const got = facts(files);
  // a part is a [name, file] pair; a bare name takes the file of its own record, as strategy parts do
  return got.records.flatMap(r => (r.groups || []).map(g => ({ ...g, owner: r.name, parts: g.parts.map(p => (Array.isArray(p) ? p : [p, r.file])) })));
}

test("a singleton keeps its only object in a static field", () => {
  const got = signGroups({
    "a.js":
      "class Only {\n static instance;\n static get() {\n  if (!Only.instance) Only.instance = new Only();\n  return Only.instance;\n }\n}",
  });
  assert.deepEqual(got.map(g => [g.kind, g.name, g.parts]), [["singleton", "a.Only", [["a.Only", "a.js"]]]]);
});

test("a singleton through a nullish assignment or an early return", () => {
  for (const text of [
    "class Only {\n static get() { return Only.instance ??= new Only(); }\n}",
    "class Only {\n static instance;\n static get() { if (Only.instance) return Only.instance; Only.instance = new Only(); return Only.instance; }\n}",
    "class Only {\n static instance;\n static get() { if (Only.instance !== null) { return Only.instance; } Only.instance = new Only(); return Only.instance; }\n}",
  ]) {
    const got = signGroups({ "a.js": text });
    assert.deepEqual(got.map(g => [g.kind, g.name, g.parts]), [["singleton", "a.Only", [["a.Only", "a.js"]]]], text);
  }
});

test("not a singleton: a new object each time, an unconditional field, another class", () => {
  for (const text of [
    "class Plain { static create() { return new Plain(); } }",
    "class Plain { static instance; static get() { Plain.instance = new Plain(); return Plain.instance; } }",
    "class Plain { static instance; static get() { if (!Plain.instance) Plain.instance = new Plain(); return new Plain(); } }",
    "class Plain { static instance; static get() { if (!Plain.instance) Plain.instance = new Other(); return Plain.instance; } }",
  ])
    assert.deepEqual(signGroups({ "a.js": text }), [], text);
});

test("an iterator walks its own items through Symbol.iterator", () => {
  for (const text of [
    "class Bag { constructor(items) { this.items = items; } *[Symbol.iterator]() { yield* this.items; } }",
    "class Bag {\n constructor(items) { this.items = items; }\n async *[Symbol.asyncIterator]() { for (const x of this.items) yield x; }\n }",
  ]) {
    const got = signGroups({ "a.js": text });
    assert.deepEqual(got.map(g => [g.kind, g.name, g.parts]), [["iterator", "a.Bag", [["a.Bag", "a.js"]]]]);
  }
});

test("not an iterator: no own items, another symbol, a plain method", () => {
  for (const text of [
    "class Bag { [Symbol.iterator]() { return [][Symbol.iterator](); } }",
    "class Bag { [Symbol.iterator]() { return this; } }",
    "class Bag { [Symbol.toStringTag]() { return this.name; } }",
    "class Bag { iterator() { return this.items; } }",
  ])
    assert.deepEqual(signGroups({ "a.js": text }), [], text);
});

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

test("a Set holder with subscribe and notify functions is an observer", () => {
  const text = [
    "const listeners = new Set();",
    "function subscribe(fn) { listeners.add(fn); }",
    "function notify(payload) { for (const fn of listeners) fn(payload); }",
    "function unsubscribe(fn) { listeners.delete(fn); }",
  ].join("\n");
  const got = signGroups({ "a.js": text });
  assert.deepEqual(got.map(g => [g.kind, g.name, g.parts]), [["observer", "a.listeners", [["a.notify", "a.js"], ["a.subscribe", "a.js"]]]]);
  assert.equal(got[0].unsubscribe, true);
});

test("a Map of Sets through .get, Array.from and a local alias is an observer", () => {
  const text = [
    "const byKey = new Map();",
    "function subscribe(key, fn) {",
    " let set = byKey.get(key);",
    " if (!set) { set = new Set(); byKey.set(key, set); }",
    " set.add(fn);",
    "}",
    "function notify(key, payload) {",
    " const set = byKey.get(key);",
    " if (set) for (const fn of Array.from(set)) fn(payload);",
    "}",
  ].join("\n");
  const got = signGroups({ "a.js": text });
  assert.deepEqual(got.map(g => [g.kind, g.name, g.parts]), [["observer", "a.byKey", [["a.notify", "a.js"], ["a.subscribe", "a.js"]]]]);
});

test("an array holder pushed to and walked with forEach is an observer", () => {
  const text = [
    "const handlers = [];",
    "function subscribe(fn) { handlers.push(fn); }",
    "function notify(payload) { handlers.forEach(fn => fn(payload)); }",
  ].join("\n");
  const got = signGroups({ "a.js": text });
  assert.deepEqual(got.map(g => [g.kind, g.name, g.parts]), [["observer", "a.handlers", [["a.notify", "a.js"], ["a.subscribe", "a.js"]]]]);
});

test("an object holder whose values are arrays is an observer", () => {
  const text = [
    "const byKey = {};",
    "function subscribe(key, fn) { if (!byKey[key]) byKey[key] = []; byKey[key].push(fn); }",
    "function notify(key, payload) { const list = byKey[key]; if (list) for (const fn of list) fn(payload); }",
  ].join("\n");
  const got = signGroups({ "a.js": text });
  assert.deepEqual(got.map(g => [g.kind, g.name, g.parts]), [["observer", "a.byKey", [["a.notify", "a.js"], ["a.subscribe", "a.js"]]]]);
});

test("a holder in an enclosing function, and a class field, are observers", () => {
  const made = [
    "function makeBus() {",
    " const listeners = new Set();",
    " function subscribe(fn) { listeners.add(fn); }",
    " function notify(payload) { for (const fn of listeners) fn(payload); }",
    " return { subscribe, notify };",
    "}",
  ].join("\n");
  assert.deepEqual(signGroups({ "a.js": made }).map(g => [g.kind, g.name, g.parts]),
    [["observer", "a.makeBus.listeners", [["a.makeBus.notify", "a.js"], ["a.makeBus.subscribe", "a.js"]]]]);
  const bus = [
    "class Bus {",
    " constructor() { this.listeners = new Set(); }",
    " subscribe(fn) { this.listeners.add(fn); }",
    " notify(payload) { for (const fn of this.listeners) fn(payload); }",
    "}",
  ].join("\n");
  assert.deepEqual(signGroups({ "a.js": bus }).map(g => [g.kind, g.name, g.parts]),
    [["observer", "a.Bus.listeners", [["a.Bus.notify", "a.js"], ["a.Bus.subscribe", "a.js"]]]]);
});

test("not an observer: a queue, a pipe list, tasks built and run in one function, addEventListener, objects not functions", () => {
  for (const text of [
    "const queue = [];\nfunction enqueue(fn) { queue.push(fn); }\nfunction drain() { for (const fn of queue) { fn(); queue.shift(); } }",
    "const steps = [];\nfunction add(fn) { steps.push(fn); }\nfunction run(x) { for (const fn of steps) { x = fn(x); } return x; }",
    "function run() { const tasks = []; tasks.push(() => {}); tasks.push(() => {}); for (const fn of tasks) fn(); }",
    "function subscribe(fn) { window.addEventListener('change', fn); }\nfunction notify() {}",
    "const sessions = new Set();\nfunction track(session) { sessions.add(session); }\nfunction closeAll() { for (const session of sessions) session.destroy(); }",
    "const listeners = new Set();\nfunction subscribe(fn) { listeners.add(fn); }",
  ])
    assert.deepEqual(signGroups({ "a.js": text }), [], text);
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

test("an unsubscribe by filter written back is marked on the observer group", () => {
  const text = [
    "const listeners = [];",
    "function subscribe(fn) { listeners.push(fn); }",
    "function notify(payload) { for (const fn of listeners) fn(payload); }",
    "function unsubscribe(fn) { listeners = listeners.filter(one => one !== fn); }",
  ].join("\n");
  const got = signGroups({ "a.js": text });
  assert.deepEqual(got.map(g => [g.kind, g.name, g.parts]), [["observer", "a.listeners", [["a.notify", "a.js"], ["a.subscribe", "a.js"]]]]);
  assert.equal(got[0].unsubscribe, true);
});

test("a context given out as a Provider and read elsewhere is a provider", () => {
  const got = signGroups({ "a.js": [
    "import React, {createContext, useContext} from 'react';",
    "export const PageContext = createContext(null);",
    "export function Shell(){ return <PageContext.Provider value={{}}><Child/></PageContext.Provider>; }",
    "export function Child(){ const v = useContext(PageContext); return null; }",
  ].join("\n") });
  assert.deepEqual(got.map(g => [g.kind, g.name, g.parts]), [["provider", "a.PageContext", [["a.Child", "a.js"], ["a.Shell", "a.js"]]]]);
  const cross = signGroups({
    "d1.js": "export const ThemeContext = require('react').createContext(null);",
    "d2.js": [
      "import {ThemeContext} from './d1.js';",
      "import {useContext} from 'react';",
      "export function App(){ return <ThemeContext.Provider value={{}}><Child/></ThemeContext.Provider>; }",
      "export function Child(){ useContext(ThemeContext); return null; }",
    ].join("\n"),
  });
  assert.deepEqual(cross.map(g => [g.kind, g.name, g.parts]), [["provider", "d1.ThemeContext", [["d2.App", "d2.js"], ["d2.Child", "d2.js"]]]]);
  const vue = signGroups({ "a.js": [
    "export function setupParent(){ provide('theme', {dark: true}); }",
    "export function setupChild(){ return inject('theme'); }",
  ].join("\n") });
  assert.deepEqual(vue.map(g => [g.kind, g.name, g.parts]), [["provider", "a.theme", [["a.setupChild", "a.js"], ["a.setupParent", "a.js"]]]]);
  for (const text of [
    "import {createContext} from 'react';\nconst Ctx = createContext(null);\nfunction App(){ return <Ctx.Provider value={{}}/>; }",
    "import {createContext, useContext} from 'react';\nconst Ctx = createContext(null);\nfunction Reader(){ useContext(Ctx); return null; }",
  ]) assert.deepEqual(signGroups({ "a.js": text }), [], text);
});

test("an IIFE giving back three or more inner functions with something private is a module", () => {
  const text = [
    "window.Kit = (function () {",
    " function drawSquare(x) { return x; }",
    " function drawCircle(x) { return x; }",
    " function drawTriangle(x) { return x; }",
    " function secretHelper(x) { return x; }",
    " return { drawSquare, drawCircle, drawTriangle };",
    "})();",
  ].join("\n");
  assert.deepEqual(signGroups({ "a.js": text }).map(g => [g.kind, g.name, g.parts]),
    [["module", "a.Kit", [["a.Kit.drawCircle", "a.js"], ["a.Kit.drawSquare", "a.js"], ["a.Kit.drawTriangle", "a.js"]]]]);
  for (const text of [
    "window.Kit = (function () { function drawSquare(x) { return x; } function drawCircle(x) { return x; } function drawTriangle(x) { return x; } return { drawSquare, drawCircle, drawTriangle }; })();",
    "const kit = (function () { function drawSquare(x) { return x; } function drawCircle(x) { return x; } return { drawSquare, drawCircle }; })();",
    "function drawSquare(x) { return x; } function drawCircle(x) { return x; } function drawTriangle(x) { return x; }",
  ]) assert.deepEqual(signGroups({ "a.js": text }), [], text);
});

test("not an observer: deferred work run once, or emptied after the walk", () => {
  for (const text of [
    "const pending = [];\nfunction run(action) { pending.push(action); }\nfunction flush() { for (const action of pending) action(); }",
    "const tasks = [];\nfunction queue(fn) { tasks.push(fn); }\nfunction runAll() { tasks.forEach(fn => fn()); tasks.length = 0; }",
    "const tasks = [];\nfunction queue(fn) { tasks.push(fn); }\nfunction runAll(x) { tasks.forEach(fn => fn(x)); tasks.length = 0; }",
  ])
    assert.deepEqual(signGroups({ "a.js": text }), [], text);
});

test("a subscriber can leave by splice, and objects with one method are observers", () => {
  const spliced = [
    "const handlers = [];",
    "function subscribe(fn) { handlers.push(fn); }",
    "function notify(payload) { for (const fn of handlers) fn(payload); }",
    "function unsubscribe(fn) { handlers.splice(handlers.indexOf(fn), 1); }",
  ].join("\n");
  assert.deepEqual(signGroups({ "a.js": spliced }).map(g => [g.kind, g.name, g.parts]),
    [["observer", "a.handlers", [["a.notify", "a.js"], ["a.subscribe", "a.js"]]]]);
  const classic = [
    "class Product {",
    " constructor() { this.actions = []; }",
    " register(observer) { this.actions.push(observer); }",
    " unregister(observer) { this.actions = this.actions.filter(el => el !== observer); }",
    " notifyAll() { this.actions.forEach(el => el.update(this)); }",
    "}",
  ].join("\n");
  assert.deepEqual(signGroups({ "a.js": classic }).map(g => [g.kind, g.name, g.parts]),
    [["observer", "a.Product.actions", [["a.Product.notifyAll", "a.js"], ["a.Product.register", "a.js"]]]]);
  const noLeave = [
    "class Product {",
    " constructor() { this.actions = []; }",
    " register(observer) { this.actions.push(observer); }",
    " notifyAll() { this.actions.forEach(el => el.update(this)); }",
    "}",
  ].join("\n");
  assert.deepEqual(signGroups({ "a.js": noLeave }), []);
});

test("a wrapper that always passes the call on is a decorator", () => {
  const text = [
    "class Mail { send(x) {} }",
    "class Wrap extends Mail {",
    " constructor(inner) { super(); this.inner = inner; }",
    " send(x) { return this.inner.send(x); }",
    "}",
  ].join("\n");
  const got = signGroups({ "a.js": text });
  assert.deepEqual(got.map(g => [g.kind, g.name, g.parts]), [["decorator", "a.Mail", [["a.Wrap", "a.js"]]]]);
});

test("a wrapper that refuses or gives what it kept is a proxy", () => {
  for (const body of [
    "if (x in this.kept) return this.kept[x]; return this.inner.send(x);",
    "if (!x) throw new Error('no'); return this.inner.send(x);",
    "return this.kept[x] ??= this.inner.send(x);",
    "return this.kept[x] || this.inner.send(x);",
  ]) {
    const text = [
      "class Mail { send(x) {} }",
      "class Wrap extends Mail {",
      " constructor(inner) { super(); this.inner = inner; this.kept = {}; }",
      " send(x) { " + body + " }",
      "}",
    ].join("\n");
    const got = signGroups({ "a.js": text });
    assert.deepEqual(got.map(g => [g.kind, g.name, g.parts]), [["proxy", "a.Mail", [["a.Wrap", "a.js"]]]], body);
  }
});

test("a wrapper that does its work on some way and passes the rest is a chain", () => {
  const texts = [
    [
      "class Mail { send(x) {} }",
      "class Wrap extends Mail {",
      " constructor(next) { super(); this.next = next; }",
      " send(x) { if (x > 1) return this.work(x); return this.next.send(x); }",
      " work(x) { return x; }",
      "}",
    ].join("\n"),
    [
      "class Mail { send(x) {} }",
      "class Wrap extends Mail {",
      " constructor(next) { super(); this.next = next; }",
      " send(x) { if (this.next) return this.next.send(x); return this.work(x); }",
      " work(x) { return x; }",
      "}",
    ].join("\n"),
    [
      "class Mail { send(x) {} }",
      "class Wrap extends Mail {",
      " send(x, next) { return next.send(x); }",
      "}",
    ].join("\n"),
    [
      "class Mail { send(x) {} }",
      "class Wrap extends Mail {",
      " send(x, next) { return next(x); }",
      "}",
    ].join("\n"),
  ];
  for (const text of texts) {
    const got = signGroups({ "a.js": text });
    assert.deepEqual(got.map(g => [g.kind, g.name]), [["chain_of_responsibility", "a.Mail"]], text);
  }
});

test("not a wrapper: no own interface, a field not given, no forwarding call", () => {
  for (const text of [
    "class Mail { send(x) {} }\nclass Plain { send(x) { return this.inner.send(x); } }",
    "class Mail { send(x) {} }\nclass Wrap { send(x) { return this.inner.send(x); } }",
    "class Mail { send(x) {} }\nclass Wrap extends Mail { constructor() { super(); this.inner = new Mail(); } send(x) { return this.inner.send(x); } }",
    "class Mail { send(x) {} }\nclass Wrap extends Mail { constructor(inner) { super(); this.inner = inner; } send(x) { return x; } }",
    "class Mail { send(x) {} }\nclass Wrap extends Mail { send(x) { return this.inner.send(x); } }",
    "class Mail { send(x) {} }\nclass Wrap extends Mail { constructor(inner) { super(); this.inner = inner; } send(x) { return this.inner.other(x); } }",
  ])
    assert.deepEqual(signGroups({ "a.js": text }), [], text);
});

test("a TypeScript wrapper proves its interface through implements and a typed field", () => {
  const got = signGroups({
    "a.ts": "interface Mail { send(x: string): void; }\nclass Wrap implements Mail { constructor(private inner: Mail) {} send(x: string) { return this.inner.send(x); } }",
  });
  assert.deepEqual(got.map(g => [g.kind, g.name, g.parts]), [["decorator", "a.Mail", [["a.Wrap", "a.ts"]]]]);
});

test("a composite loops over its children and calls its own method on them", () => {
  const texts = [
    [
      "interface Item { render(): void; }",
      "class Group implements Item {",
      " constructor(private children: Item[]) {}",
      " render() { for (const child of this.children) child.render(); }",
      "}",
    ].join("\n"),
    [
      "class Item { render() {} }",
      "class Group extends Item {",
      " constructor(children) { super(); this.children = children; }",
      " render() { this.children.forEach(child => child.render()); }",
      "}",
    ].join("\n"),
  ];
  for (const text of texts) {
    const got = signGroups({ "a.ts": text });
    assert.deepEqual(got.map(g => [g.kind, g.name, g.parts]), [["composite", "a.Item", [["a.Group", "a.ts"]]]], text);
  }
});

test("not a composite: a single field, a child that is not of the interface, no call on the child", () => {
  for (const text of [
    "interface Item { render(): void; }\nclass Group { constructor(private child: Item) {} render() { return this.child.render(); } }",
    "interface Item { render(): void; }\nclass Group implements Item { constructor(private children: string[]) {} render() { for (const child of this.children) child.length; } }",
    "interface Item { render(): void; }\nclass Group implements Item { constructor(private children: Item[]) {} render() { for (const child of this.children) this.other(child); } }",
    "class Group { render() { for (const child of this.children) child.render(); } }",
  ])
    assert.deepEqual(signGroups({ "a.ts": text }), [], text);
});

test("a visitor receives the class through accept(visitor) and visitX(this)", () => {
  const text = [
    "class Shape { accept(visitor) {} }",
    "class Text extends Shape { accept(visitor) { return visitor.visitText(this); } }",
    "class Image extends Shape { accept(visitor) { return visitor.visitImage(this); } }",
  ].join("\n");
  const got = signGroups({ "a.js": text });
  assert.deepEqual(got.map(g => [g.kind, g.name, g.parts]), [["visitor", "a.Shape", [["a.Image", "a.js"], ["a.Text", "a.js"]]]]);
});

test("a single class can be a visitor without an ancestor", () => {
  const got = signGroups({ "a.js": "class Text { accept(visitor) { return visitor.visitText(this); } }" });
  assert.deepEqual(got.map(g => [g.kind, g.name, g.parts]), [["visitor", "a.Text", [["a.Text", "a.js"]]]]);
});

test("not a visitor: no visit call, no this, no visitor parameter", () => {
  for (const text of [
    "class Text { accept(visitor) { return visitor.render(this); } }",
    "class Text { accept(visitor) { return visitor.visitText(other); } }",
    "class Text { accept(visitor) { return visitText(this); } }",
    "class Text { accept() { return this.visitText(this); } }",
  ])
    assert.deepEqual(signGroups({ "a.js": text }), [], text);
});

test("three functions one after another take the same data and give it back", () => {
  const text = [
    "function one(x) { return x; }",
    "function two(x) { return x; }",
    "function three(x) { return x; }",
    "function run(x) { x = one(x); x = two(x); x = three(x); return x; }",
  ].join("\n");
  const got = signGroups({ "a.js": text });
  assert.deepEqual(got.map(g => [g.kind, g.name, g.parts]), [["pipes_and_filters", "a.run", [["a.one", "a.js"], ["a.three", "a.js"], ["a.two", "a.js"]]]]);
});

test("a nested pipe counts from the inside out, and a class method can lead a pipe", () => {
  const text = [
    "function one(x) { return x; }",
    "function two(x) { return x; }",
    "function three(x) { return x; }",
    "class Pipe { run(x) { x = one(two(x)); x = three(x); return x; } }",
  ].join("\n");
  const got = signGroups({ "a.js": text });
  assert.deepEqual(got.map(g => [g.kind, g.name, g.parts]), [["pipes_and_filters", "a.Pipe.run", [["a.one", "a.js"], ["a.three", "a.js"], ["a.two", "a.js"]]]]);
});

test("not a pipe: two functions, the same function twice, data not handed back, different data", () => {
  const base = "function one(x) { return x; }\nfunction two(x) { return x; }\nfunction three(x) { return x; }\n";
  for (const text of [
    base + "function run(x) { x = one(x); x = two(x); return x; }",
    base + "function run(x) { x = one(x); x = one(x); x = two(x); return x; }",
    base + "function run(x) { one(x); two(x); three(x); }",
    base + "function run(x) { x = one(y); x = two(x); x = three(x); return x; }",
    base + "function run(x) { x = one(x); x = two(x); x = three(y); return x; }",
  ])
    assert.deepEqual(signGroups({ "a.js": text }), [], text);
});

test("a parent calls its own method and three children return a new object from it", () => {
  const text = [
    "class Product {}",
    "class Factory { make() { return this.create(); } create() { return null; } }",
    "class A extends Factory { create() { return new Product(); } }",
    "class B extends Factory { create() { return new Product(); } }",
    "class C extends Factory { create() { return new Product(); } }",
  ].join("\n");
  const got = signGroups({ "a.js": text });
  assert.deepEqual(got.map(g => [g.kind, g.name, g.parts]), [["factory_method", "a.Factory::create", [["a.A", "a.js"], ["a.B", "a.js"], ["a.C", "a.js"]]]]);
});

test("not a factory method: two children, a foreign object, a null return, no parent call, no parent", () => {
  const product = "class Product {}\n";
  for (const text of [
    product + "class F { make() { return this.create(); } create() {} }\nclass A extends F { create() { return new Product(); } }\nclass B extends F { create() { return new Product(); } }",
    product + "class F { make() { return this.create(); } create() {} }\nclass A extends F { create() { return new Date(); } }\nclass B extends F { create() { return new Product(); } }\nclass C extends F { create() { return new Product(); } }",
    product + "class F { make() { return this.create(); } create() {} }\nclass A extends F { create() { return null; } }\nclass B extends F { create() { return new Product(); } }\nclass C extends F { create() { return new Product(); } }",
    product + "class F { make() { return 1; } create() {} }\nclass A extends F { create() { return new Product(); } }\nclass B extends F { create() { return new Product(); } }\nclass C extends F { create() { return new Product(); } }",
    product + "class A { create() { return new Product(); } }\nclass B { create() { return new Product(); } }\nclass C { create() { return new Product(); } }",
  ])
    assert.deepEqual(signGroups({ "a.js": text }), [], text);
});

test("a state context passes calls to its state, and three state classes put the next state in it", () => {
  const ts = [
    "class Context {",
    " constructor(private state: State) {}",
    " handle() { return this.state.handle(this); }",
    " setState(state: State) { this.state = state; }",
    "}",
    "class State { handle(ctx: Context): void {} }",
    "class Red extends State { handle(ctx: Context) { ctx.setState(new Green()); } }",
    "class Green extends State { handle(ctx: Context) { ctx.setState(new Blue()); } }",
    "class Blue extends State { handle(ctx: Context) { ctx.setState(new Red()); } }",
  ].join("\n");
  const js = [
    "class Context {",
    " constructor(state) { this.state = state; }",
    " handle() { return this.state.handle(this); }",
    " setState(state) { this.state = state; }",
    "}",
    "class State { handle(ctx) {} }",
    "class Red extends State { handle(ctx) { ctx.state = new Green(); } }",
    "class Green extends State { handle(ctx) { ctx.state = new Blue(); } }",
    "class Blue extends State { handle(ctx) { ctx.state = new Red(); } }",
  ].join("\n");
  for (const [file, text] of [["a.ts", ts], ["a.js", js]]) {
    const got = signGroups({ [file]: text });
    assert.deepEqual(got.map(g => [g.kind, g.name, g.parts, g.owner]), [["state", "a.State", [["a.Blue", file], ["a.Green", file], ["a.Red", file]], "a.Context"]], text);
  }
});

test("not a state: two state classes, no context call, next state outside the family, no field write", () => {
  const state = [
    "class Context { constructor(private state: State) {} handle() { return this.state.handle(this); } setState(state: State) { this.state = state; } }",
    "class State { handle(ctx: Context): void {} }",
    "class Red extends State { handle(ctx: Context) { ctx.setState(new Green()); } }",
    "class Green extends State { handle(ctx: Context) { ctx.setState(new Red()); } }",
  ].join("\n");
  const base = [
    "class Context { constructor(private state: State) {} handle() { return this.state.handle(this); } setState(state: State) { this.state = state; } }",
    "class State { handle(ctx: Context): void {} }",
    "class Other {}",
  ].join("\n");
  for (const text of [
    state,
    base + "\nclass Red extends State { handle(ctx: Context) { ctx.setState(new Other()); } }\nclass Green extends State { handle(ctx: Context) { ctx.setState(new Other()); } }\nclass Blue extends State { handle(ctx: Context) { ctx.setState(new Other()); } }",
    [
      "class Context { constructor(private state: State) {} handle() { return this.state.handle(this); } }",
      "class State { handle(ctx: Context): void {} }",
      "class Red extends State { handle(ctx: Context) { ctx.setState(new Green()); } }",
      "class Green extends State { handle(ctx: Context) { ctx.setState(new Blue()); } }",
      "class Blue extends State { handle(ctx: Context) { ctx.setState(new Red()); } }",
    ].join("\n"),
    [
      "class Context { constructor(private state: State) {} handle() { return this.state.handle(this); } setState(state: State) { this.state = state; } }",
      "class State { handle(ctx: Context): void {} }",
      "class Red extends State { handle(ctx: Context) { ctx.other = new Green(); } }",
      "class Green extends State { handle(ctx: Context) { ctx.other = new Blue(); } }",
      "class Blue extends State { handle(ctx: Context) { ctx.other = new Red(); } }",
    ].join("\n"),
    [
      "class Context { constructor(private state: State) {} handle() { return this.state.handle(this); } setState(state: State) { this.state = state; } }",
      "class State { handle(ctx: Context): void {} }",
      "class Red extends State { handle(ctx: Context) { return 1; } }",
      "class Green extends State { handle(ctx: Context) { return 2; } }",
      "class Blue extends State { handle(ctx: Context) { return 3; } }",
    ].join("\n"),
  ])
    assert.deepEqual(signGroups({ "a.ts": text }), [], text);
});
