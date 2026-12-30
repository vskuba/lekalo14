"use strict";
// node --test signs/module/js_test.js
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

test("an IIFE giving back three or more inner functions with something private is a module", () => {
  const text = [
    "window.Kit = (function () {",
    " function drawSquare(x) { return x; }",
    " function drawCircle(x) { return x; }",
    " function drawTriangle(x) { return x; }",
    " function secretHelper(x) { return x; }",
    " return { drawSquare, drawCircle, drawTriangle };",
    "})();",
  ].join("\n");
  assert.deepEqual(signGroups({ "a.js": text }).map(g => [g.kind, g.name, g.parts]),
    [["module", "a.Kit", [["a.Kit.drawCircle", "a.js"], ["a.Kit.drawSquare", "a.js"], ["a.Kit.drawTriangle", "a.js"]]]]);
  for (const text of [
    "window.Kit = (function () { function drawSquare(x) { return x; } function drawCircle(x) { return x; } function drawTriangle(x) { return x; } return { drawSquare, drawCircle, drawTriangle }; })();",
    "const kit = (function () { function drawSquare(x) { return x; } function drawCircle(x) { return x; } return { drawSquare, drawCircle }; })();",
    "function drawSquare(x) { return x; } function drawCircle(x) { return x; } function drawTriangle(x) { return x; }",
  ]) assert.deepEqual(signGroups({ "a.js": text }), [], text);
});
