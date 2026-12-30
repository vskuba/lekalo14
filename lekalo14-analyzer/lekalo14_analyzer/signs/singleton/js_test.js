"use strict";
// node --test signs/singleton/js_test.js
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
