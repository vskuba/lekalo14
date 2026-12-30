"use strict";
// node --test signs/visitor/js_test.js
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
