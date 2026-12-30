"use strict";
// Module: an immediately called function gives back an object of three or more inner
// functions and keeps something private.
const path = require("path");
const { lineOf, isCall, isFunction, walk, keyName, moduleOf } = require("../../js/signs_js.js");

const SOURCE = /\.(?:js|jsx|mjs|cjs|ts|tsx)$/;

const lastName = n => {
  if (!n) return null;
  if (n.type === "Identifier") return n.name;
  if ((n.type === "MemberExpression" || n.type === "OptionalMemberExpression") && !n.computed) return keyName(n.property);
  return null;
};

class ModuleSign {
  constructor() {
    this.found = []; // {owner, name, file, line, parts}
  }

  read(signs, file) {
    const tree = signs.asts.get(file);
    if (!tree) return;
    walk(tree, node => {
      if (!isCall(node) || !isFunction(node.callee) || node.callee.params.length || node.arguments.length || !node.callee.body || node.callee.body.type !== "BlockStatement") return;
      // the result must be kept: a variable, an assignment, or an export
      let kept = null;
      const parent = node.parent;
      if (parent && parent.type === "VariableDeclarator" && parent.init === node && parent.id.type === "Identifier") kept = parent.id.name;
      else if (parent && parent.type === "AssignmentExpression" && parent.operator === "=" && parent.right === node) kept = lastName(parent.left);
      else if (parent && parent.type === "ExportDefaultDeclaration" && parent.declaration === node) kept = path.basename(file).replace(SOURCE, "");
      if (!kept) return;
      const declared = new Map(); // top-level name => node
      for (const stmt of node.callee.body.body) {
        if (stmt.type === "FunctionDeclaration" && stmt.id) declared.set(stmt.id.name, stmt);
        else if (stmt.type === "VariableDeclaration")
          for (const v of stmt.declarations) if (v.id && v.id.type === "Identifier") declared.set(v.id.name, v);
      }
      let returned = null;
      for (const stmt of node.callee.body.body)
        if (stmt.type === "ReturnStatement" && stmt.argument && stmt.argument.type === "ObjectExpression") returned = stmt.argument;
      if (!returned) return;
      const exported = [];
      for (const prop of returned.properties) {
        if (prop.type !== "ObjectProperty") continue;
        if (isFunction(prop.value)) exported.push(keyName(prop.key));
        else if (prop.value && prop.value.type === "Identifier" && declared.has(prop.value.name)) { const d = declared.get(prop.value.name); if (d.type === "FunctionDeclaration" || (d.type === "VariableDeclaration" || d.type === "VariableDeclarator") && isFunction(d.init || d)) exported.push(prop.value.name); }
      }
      if (exported.length < 3) return;
      if ([...declared.keys()].every(name => exported.includes(name))) return; // nothing is kept private
      const owner = signs.ownerOf(file);
      if (!owner) return;
      const parts = [...new Set(exported.map(name => moduleOf(file) + "." + kept + "." + name))].map(n => [n, file]);
      this.found.push({ owner, name: moduleOf(file) + "." + kept, file, line: lineOf(node), parts });
    });
  }

  join(signs) {
    for (const one of this.found) {
      signs.addGroup(one.owner, "module", one.name, one.file, one.line, one.parts);
    }
  }
}

module.exports = ModuleSign;
