// node --test src/engine_test.js
const test = require("node:test"),
  assert = require("node:assert"),
  fs = require("fs"),
  path = require("path");
// four parts in one file; the last part is far from the others, so it joins
// the ward circle last. The pattern must still be named only with all four.
function dt() {
  const DT = {
    dim: 8,
    sb: 1,
    // signed bytes, 8 per method: three parts are at the same place, the last is far away
    B: Buffer.from([0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 10, 0, 0, 0, 0, 0, 0, 0]).toString("base64"),
    P: [
      [0, 0, 0, 0, 0, 0, 0, 0],
      [0, 0, 0, 0, 0, 0, 0, 0],
    ],
    cat: [
      ["collect", "List processing", "Processing", "collect"],
      ["if", "Condition", "Decisions", "if"],
    ],
    files: ["src/shapes.js"],
    prov: [],
    ob: [],
    ct: [],
    cls: [["shapes", 0, -1, 0, 0, [], [], "", -1, "Shapes", [], "module"]],
    m: [
      [0, "circleOf", "Circle of", [0]],
      [0, "squareOf", "Square of", [1]],
      [0, "triangleOf", "Triangle of", [2]],
      [0, "hexagonOf", "Hexagon of", [3]],
    ],
    h: [
      [0, 0, 1, "x"],
      [1, 0, 2, "x"],
      [2, 0, 3, "x"],
      [3, 0, 4, "x"],
    ],
    pj: {
      share: 0.7,
      near: 0.45,
      files: 3,
      single: [],
      composite: [],
      repeat: { share: 0.6, providers: 3 },
      signs: [
        {
          kind: "strategy",
          say: "Strategy",
          found: "stand behind the table {name}",
          place: "One is taken by key in {place}",
        },
      ],
    },
    fg: [
      [
        "strategy",
        "SHAPE",
        "src/choose.js",
        12,
        4,
        [
          [0, [0]],
          [1, [1]],
          [2, [2]],
          [3, [3]],
        ],
        [
          ["circleOf", "src/shapes.js"],
          ["squareOf", "src/shapes.js"],
          ["triangleOf", "src/shapes.js"],
          ["hexagonOf", "src/shapes.js"],
        ],
      ],
    ],
  };
  return DT;
}

test("a same-file part joins the circle before the pattern is named", () => {
  const engine = new Function(fs.readFileSync(path.join(__dirname, "engine.js"), "utf8") + ";return engine")()(dt());
  const out = engine(["collect"]);
  const texts = out.groupPatterns.filter(Boolean).map(p => p[2]).filter(t => t.includes("stand behind the table SHAPE"));
  assert.ok(texts.length >= 1, "the strategy is found");
  assert.ok(texts.every(t => t.includes("4 of its 4 parts are here")), texts.join(" | "));
  assert.ok(texts.every(t => !t.includes("3 of its 4 parts")), texts.join(" | "));
});

test("a part that another find has taken is not waited for", () => {
  const data = dt(),
    others = 6,
    owners = [[3, [0]]];
  // the last part of SHAPE belongs to COLOUR too, and stands there among many functions
  for (let i = 0; i < others; i++) {
    data.m.push([0, "other" + i, "Other " + i, [4 + i]]);
    data.h.push([4 + i, 0, 5 + i, "x"]);
    owners.push([4 + i, [1 + (i % 2)]]);
  }
  data.B = Buffer.concat([Buffer.from(data.B, "base64"), ...Array(others).fill(Buffer.from([10, 0, 0, 0, 0, 0, 0, 0]))]).toString("base64");
  const colour = ["strategy", "COLOUR", "src/choose.js", 40, 3, owners, ["a", "b", "c"].map(x => [x, "src/shapes.js"])];
  data.fg = [colour, ...data.fg];
  const engine = new Function(fs.readFileSync(path.join(__dirname, "engine.js"), "utf8") + ";return engine")()(data);
  const texts = engine(["collect"]).groupPatterns.flatMap(p => (p && p[2].includes("the table SHAPE") ? [p[2]] : []));
  assert.equal(texts.length, 1, texts.join(" | "));
  assert.ok(texts[0].includes("3 of its 4 parts are here"), texts[0]);
});

test("a found design pattern goes before a pattern of files, a described one before both", () => {
  const colours = lk => {
    const engine = new Function(fs.readFileSync(path.join(__dirname, "engine.js"), "utf8") + ";return engine")()({ ...dt(), ...lk });
    return engine(["collect"]).methods.map(m => m[4]);
  };
  const files = ["other", "A file", -1, "", 0],
    design = ["choice", "A choice", -1, "strategy", 1];
  assert.deepEqual(colours({}), [0, 0, 0, 0], "found, nothing is described");
  assert.deepEqual(colours({ lk: { g: [files], c: [0] } }), [0, 0, 0, 0], "found inside a pattern of files");
  assert.deepEqual(colours({ fg: [], lk: { g: [files], c: [0] } }), [4, 4, 4, 4], "a pattern of files alone");
  assert.deepEqual(colours({ lk: { g: [design, ["part", "A part", 0, "", 0]], c: [1] } }), [3, 3, 3, 3], "inside a described design pattern");
});

test("a circle is named after its file and its pieces by the language of the page", () => {
  const said = (own, file, kind = "module") => {
    const data = { ...dt(), own, fg: [], files: [file] };
    data.cls[0][11] = kind;
    const engine = new Function(fs.readFileSync(path.join(__dirname, "engine.js"), "utf8") + ";return engine")()(data);
    return engine(["collect"]).groupNames.at(-1);
  };
  assert.equal(said("py", "pkg/deep/mod_a.py")[0], "Mod A");
  assert.equal(said("py", "pkg/tools/__init__.py")[0], "Tools", "a package bears the name of its folder");
  assert.equal(said("js", "src/whiteListTab.js")[0], "White list tab");
  assert.match(said("php", "src/Shop.php", "class")[0], /^(Circle|Square|Triangle|Hexagon) of$/, "a PHP file gives no name");
  assert.match(said("py", "pkg/mod_a.py")[1], / in 1 module\b/);
  assert.match(said("py", "pkg/mod_a.py", "class")[1], / in 1 class\b/);
  assert.match(said("py", "pkg/mod_a.py", "interface")[1], / in 1 class\b/);
  assert.match(said("php", "src/Shop.php")[1], / in 1 class\b/);
});
