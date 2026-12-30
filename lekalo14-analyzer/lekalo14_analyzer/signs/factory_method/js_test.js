"use strict";
// node --test signs/factory_method/js_test.js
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
