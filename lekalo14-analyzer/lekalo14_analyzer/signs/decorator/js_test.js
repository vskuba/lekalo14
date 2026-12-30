"use strict";
// node --test signs/decorator/js_test.js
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
