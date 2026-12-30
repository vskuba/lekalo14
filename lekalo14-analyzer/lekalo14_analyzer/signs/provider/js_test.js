"use strict";
// node --test signs/provider/js_test.js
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

test("a context given out as a Provider and read elsewhere is a provider", () => {
  const got = signGroups({ "a.js": [
    "import React, {createContext, useContext} from 'react';",
    "export const PageContext = createContext(null);",
    "export function Shell(){ return <PageContext.Provider value={{}}><Child/></PageContext.Provider>; }",
    "export function Child(){ const v = useContext(PageContext); return null; }",
  ].join("\n") });
  assert.deepEqual(got.map(g => [g.kind, g.name, g.parts]), [["provider", "a.PageContext", [["a.Child", "a.js"], ["a.Shell", "a.js"]]]]);
  const cross = signGroups({
    "d1.js": "export const ThemeContext = require('react').createContext(null);",
    "d2.js": [
      "import {ThemeContext} from './d1.js';",
      "import {useContext} from 'react';",
      "export function App(){ return <ThemeContext.Provider value={{}}><Child/></ThemeContext.Provider>; }",
      "export function Child(){ useContext(ThemeContext); return null; }",
    ].join("\n"),
  });
  assert.deepEqual(cross.map(g => [g.kind, g.name, g.parts]), [["provider", "d1.ThemeContext", [["d2.App", "d2.js"], ["d2.Child", "d2.js"]]]]);
  const vue = signGroups({ "a.js": [
    "export function setupParent(){ provide('theme', {dark: true}); }",
    "export function setupChild(){ return inject('theme'); }",
  ].join("\n") });
  assert.deepEqual(vue.map(g => [g.kind, g.name, g.parts]), [["provider", "a.theme", [["a.setupChild", "a.js"], ["a.setupParent", "a.js"]]]]);
  for (const text of [
    "import {createContext} from 'react';\nconst Ctx = createContext(null);\nfunction App(){ return <Ctx.Provider value={{}}/>; }",
    "import {createContext, useContext} from 'react';\nconst Ctx = createContext(null);\nfunction Reader(){ useContext(Ctx); return null; }",
  ]) assert.deepEqual(signGroups({ "a.js": text }), [], text);
});
