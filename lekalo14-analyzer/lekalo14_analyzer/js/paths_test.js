"use strict";
// node --test js/paths_test.js
const test = require("node:test"),
  assert = require("node:assert"),
  fs = require("fs"),
  os = require("os"),
  path = require("path"),
  { Paths } = require("./paths.js"),
  { scan } = require("./scan_js.js");

function inProject(files, see) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "paths-js-"));
  try {
    for (const [name, text] of Object.entries(files)) {
      fs.mkdirSync(path.dirname(path.join(root, name)), { recursive: true });
      fs.writeFileSync(path.join(root, name), typeof text === "string" ? text : JSON.stringify(text));
    }
    return see(root, new Paths(root, new Set(Object.keys(files).filter(one => !one.endsWith(".json")))));
  } finally {
    fs.rmSync(root, { recursive: true });
  }
}
const options = compilerOptions => ({ compilerOptions });

test("a file beside, with or without its ending, and a folder with an index", () => {
  inProject({ "src/a.ts": "", "src/b.ts": "", "src/shop/index.ts": "", "src/c.js": "" }, (root, paths) => {
    assert.equal(paths.fileOf("src/a.ts", "./b"), "src/b.ts");
    assert.equal(paths.fileOf("src/a.ts", "./b.js"), "src/b.ts");
    assert.equal(paths.fileOf("src/a.ts", "./c.js"), "src/c.js");
    assert.equal(paths.fileOf("src/a.ts", "./shop"), "src/shop/index.ts");
    assert.equal(paths.fileOf("src/a.ts", "./none"), null);
    assert.equal(paths.fileOf("src/a.ts", "express"), null);
  });
});

test("short names of the nearest config: a star, a full name, the longest one wins, comments in the settings", () => {
  const config = `{
    // short names, "in quotes"
    "compilerOptions": { "paths": { /* two */ "@/*": ["./src/*"], "@/shop/*": ["./shops/*", "./other/*"], "db": ["./src/db.ts"], "web//x": ["./src/db"], }, },
  }`;
  inProject({ "tsconfig.json": config, "src/a.ts": "", "src/db.ts": "", "other/list.ts": "", "src/shop/list.ts": "" }, (root, paths) => {
    assert.equal(paths.fileOf("src/a.ts", "@/a"), "src/a.ts");
    assert.equal(paths.fileOf("src/a.ts", "@/shop/list"), "other/list.ts");
    assert.equal(paths.fileOf("src/a.ts", "db"), "src/db.ts");
    assert.equal(paths.fileOf("src/a.ts", "web//x"), "src/db.ts");
    assert.equal(paths.fileOf("src/a.ts", "@nestjs/common"), null);
  });
});

test("baseUrl, extends, a config of one package and one that only lists its parts", () => {
  const files = {
    "tsconfig.base.json": options({ baseUrl: ".", paths: { "@lib/*": ["libs/*"] } }),
    "libs/mail.ts": "",
    "apps/web/tsconfig.json": { extends: "../../tsconfig.base.json" },
    "apps/web/main.ts": "",
    "apps/api/tsconfig.json": options({ baseUrl: "./src" }),
    "apps/api/src/main.ts": "",
    "apps/api/src/shop/list.ts": "",
    "apps/vite/tsconfig.json": { files: [], references: [{ path: "./tsconfig.app.json" }] },
    "apps/vite/tsconfig.app.json": options({ paths: { "@/*": ["./src/*"] } }),
    "apps/vite/src/one.ts": "",
  };
  inProject(files, (root, paths) => {
    assert.equal(paths.fileOf("apps/web/main.ts", "@lib/mail"), "libs/mail.ts");
    assert.equal(paths.fileOf("apps/api/src/main.ts", "shop/list"), "apps/api/src/shop/list.ts");
    assert.equal(paths.fileOf("apps/vite/src/one.ts", "@/one"), "apps/vite/src/one.ts");
  });
});

test("a config that extends itself, a broken one and one outside the project say nothing", () => {
  inProject({ "tsconfig.json": { extends: "./tsconfig.json" }, "a.ts": "" }, (root, paths) => assert.equal(paths.fileOf("a.ts", "@/a"), null));
  inProject({ "tsconfig.json": "{ broken", "a.ts": "" }, (root, paths) => assert.equal(paths.fileOf("a.ts", "@/a"), null));
  inProject({ "tsconfig.json": { extends: "../../secret" }, "a.ts": "" }, (root, paths) => assert.equal(paths.fileOf("a.ts", "@/a"), null));
});

test("a class behind a short name and an index that only hands it on is a parent of the project", () => {
  const files = {
    "tsconfig.json": options({ paths: { "@/*": ["./src/*"] } }),
    "src/base/store.ts": "export class StoreRepository { find() { return 1; } }",
    "src/base/index.ts": "export * from './store';",
    "src/base/named.ts": "export { StoreRepository as Kept } from './store';",
  };
  for (const [name, from] of [["StoreRepository", "@/base"], ["Kept", "@/base/named"]]) {
    const text = `import { ${name} } from '${from}';\n` + ["User", "Plan", "Tool"].map(one => `export class ${one}Repository extends ${name} {}`).join("\n");
    inProject({ ...files, "src/all.ts": text }, root => {
      const found = scan(root, ["."]).records.flatMap(r => r.groups || []);
      assert.deepEqual(found.map(g => [g.kind, g.name, g.parts.length]), [["repository", "src.base.store.StoreRepository", 3]]);
    });
  }
});
