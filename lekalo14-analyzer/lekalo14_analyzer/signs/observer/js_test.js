"use strict";
// node --test signs/observer/js_test.js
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
