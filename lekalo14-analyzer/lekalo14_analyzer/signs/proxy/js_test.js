"use strict";
// node --test signs/proxy/js_test.js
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
