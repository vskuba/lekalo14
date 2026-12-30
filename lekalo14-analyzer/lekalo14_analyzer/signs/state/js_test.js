"use strict";
// node --test signs/state/js_test.js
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

test("a state context passes calls to its state, and three state classes put the next state in it", () => {
  const ts = [
    "class Context {",
    " constructor(private state: State) {}",
    " handle() { return this.state.handle(this); }",
    " setState(state: State) { this.state = state; }",
    "}",
    "class State { handle(ctx: Context): void {} }",
    "class Red extends State { handle(ctx: Context) { ctx.setState(new Green()); } }",
    "class Green extends State { handle(ctx: Context) { ctx.setState(new Blue()); } }",
    "class Blue extends State { handle(ctx: Context) { ctx.setState(new Red()); } }",
  ].join("\n");
  const js = [
    "class Context {",
    " constructor(state) { this.state = state; }",
    " handle() { return this.state.handle(this); }",
    " setState(state) { this.state = state; }",
    "}",
    "class State { handle(ctx) {} }",
    "class Red extends State { handle(ctx) { ctx.state = new Green(); } }",
    "class Green extends State { handle(ctx) { ctx.state = new Blue(); } }",
    "class Blue extends State { handle(ctx) { ctx.state = new Red(); } }",
  ].join("\n");
  for (const [file, text] of [["a.ts", ts], ["a.js", js]]) {
    const got = signGroups({ [file]: text });
    assert.deepEqual(got.map(g => [g.kind, g.name, g.parts, g.owner]), [["state", "a.State", [["a.Blue", file], ["a.Green", file], ["a.Red", file]], "a.Context"]], text);
  }
});

test("not a state: two state classes, no context call, next state outside the family, no field write", () => {
  const state = [
    "class Context { constructor(private state: State) {} handle() { return this.state.handle(this); } setState(state: State) { this.state = state; } }",
    "class State { handle(ctx: Context): void {} }",
    "class Red extends State { handle(ctx: Context) { ctx.setState(new Green()); } }",
    "class Green extends State { handle(ctx: Context) { ctx.setState(new Red()); } }",
  ].join("\n");
  const base = [
    "class Context { constructor(private state: State) {} handle() { return this.state.handle(this); } setState(state: State) { this.state = state; } }",
    "class State { handle(ctx: Context): void {} }",
    "class Other {}",
  ].join("\n");
  for (const text of [
    state,
    base + "\nclass Red extends State { handle(ctx: Context) { ctx.setState(new Other()); } }\nclass Green extends State { handle(ctx: Context) { ctx.setState(new Other()); } }\nclass Blue extends State { handle(ctx: Context) { ctx.setState(new Other()); } }",
    [
      "class Context { constructor(private state: State) {} handle() { return this.state.handle(this); } }",
      "class State { handle(ctx: Context): void {} }",
      "class Red extends State { handle(ctx: Context) { ctx.setState(new Green()); } }",
      "class Green extends State { handle(ctx: Context) { ctx.setState(new Blue()); } }",
      "class Blue extends State { handle(ctx: Context) { ctx.setState(new Red()); } }",
    ].join("\n"),
    [
      "class Context { constructor(private state: State) {} handle() { return this.state.handle(this); } setState(state: State) { this.state = state; } }",
      "class State { handle(ctx: Context): void {} }",
      "class Red extends State { handle(ctx: Context) { ctx.other = new Green(); } }",
      "class Green extends State { handle(ctx: Context) { ctx.other = new Blue(); } }",
      "class Blue extends State { handle(ctx: Context) { ctx.other = new Red(); } }",
    ].join("\n"),
    [
      "class Context { constructor(private state: State) {} handle() { return this.state.handle(this); } setState(state: State) { this.state = state; } }",
      "class State { handle(ctx: Context): void {} }",
      "class Red extends State { handle(ctx: Context) { return 1; } }",
      "class Green extends State { handle(ctx: Context) { return 2; } }",
      "class Blue extends State { handle(ctx: Context) { return 3; } }",
    ].join("\n"),
  ])
    assert.deepEqual(signGroups({ "a.ts": text }), [], text);
});
