"use strict";
// node --test signs/pipes_and_filters/js_test.js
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
