"use strict";
// node --test signs/chain_of_responsibility/js_test.js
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
