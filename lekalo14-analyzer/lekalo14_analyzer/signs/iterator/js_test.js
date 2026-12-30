"use strict";
// node --test signs/iterator/js_test.js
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
