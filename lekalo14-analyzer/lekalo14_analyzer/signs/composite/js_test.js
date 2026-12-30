"use strict";
// node --test signs/composite/js_test.js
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
