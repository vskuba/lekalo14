"use strict";
// Identity Map: the key is the parameter itself, plain or through one conversion; the
// kept thing is loaded from a store or mapper when missing, then kept under that key.
const { lineOf, isCall, isMember, walk, keyName } = require("../../js/signs_js.js");

class IdentityMapSign {
  constructor() {
    this.found = new Map(); // owner + field => {file, line}
  }

  read(signs, file) {
    for (const info of signs.classes.values()) {
      if (info.file !== file) continue;
      for (const entry of info.methods.values()) {
        if (entry.static || !entry.node || !entry.node.body || entry.node.body.type !== "BlockStatement") continue;
        const params = signs.methodParams(entry.node, file);
        if (!params.size || [...params.values()].some(p => p.rest)) continue;
        if (signs.plainReturnType(entry, file)) continue;
        const found = this.identityIn(signs, info, entry, file);
        if (found) this.found.set(info.full + "::" + found.field, { file, line: found.line });
      }
    }
  }

  join(signs) {
    for (const [key, fact] of this.found) {
      const owner = key.split("::")[0];
      const ownerRecord = signs.byName.get(owner);
      if (ownerRecord) signs.addGroup(ownerRecord, "identity_map", owner, fact.file, fact.line, [owner]);
    }
  }

  /** {field, line} for an identity-map method, or null. */
  identityIn(signs, info, entry, file) {
    const params = signs.methodParams(entry.node, file);
    const paramNames = new Set(params.keys());
    // the key: a parameter, or a local made from one call on a parameter
    const keys = new Map(); // local name => expression used as the key
    for (const name of paramNames) keys.set(name, { node: null, param: name });
    signs.ownWalk(entry.node, node => {
      if (node.type === "VariableDeclarator" && node.id && node.id.type === "Identifier" && node.init && isCall(node.init)) {
        const base = this.callBase(node.init);
        if (base && paramNames.has(base)) keys.set(node.id.name, { node: node.init, param: base });
      }
    });
    const keyOf = expr => {
      if (!expr) return null;
      while (expr.type === "TSAsExpression" || expr.type === "TSNonNullExpression") expr = expr.expression;
      if (expr.type === "Identifier" && keys.has(expr.name)) return keys.get(expr.name);
      if (isCall(expr)) {
        const base = this.callBase(expr);
        if (base && paramNames.has(base)) return { node: expr, param: base };
      }
      return null;
    };
    // reads of the map under a key, in order
    const events = [];
    signs.ownWalk(entry.node, node => {
      if (node.type === "VariableDeclarator" && node.id && node.id.type === "Identifier" && node.init) {
        const read = this.readOf(node.init, keyOf);
        if (read) events.push({ kind: "local", name: node.id.name, ...read });
        if (node.init.type === "NewExpression" || isCall(node.init)) events.push({ kind: "make", line: lineOf(node) });
      }
      if (node.type === "IfStatement") {
        const check = this.checkOf(node.test, keyOf);
        if (check) events.push({ kind: "check", ...check });
      }
      if (node.type === "ReturnStatement" && node.argument) {
        const read = this.readOf(node.argument, keyOf);
        if (read) events.push({ kind: "return", ...read });
        if (node.argument.type === "Identifier" && events.some(e => e.kind === "local" && e.name === node.argument.name)) {
          const local = events.find(e => e.kind === "local" && e.name === node.argument.name);
          events.push({ kind: "return", field: local.field, key: local.key, line: lineOf(node) });
        }
      }
      if (node.type === "AssignmentExpression" && (node.operator === "=" || node.operator === "??=" || node.operator === "||=")) {
        const put = this.putOf(node, keyOf);
        if (put) events.push({ kind: "put", ...put });
      }
      if (isCall(node) && isMember(node.callee) && !node.callee.computed && keyName(node.callee.property) === "set" &&
          node.arguments.length === 2) {
        const field = signs.thisFieldName(node.callee.object);
        const key = keyOf(node.arguments[0]);
        if (field && key) events.push({ kind: "put", field, key, line: lineOf(node), value: node.arguments[1] });
      }
      if (isCall(node) && isMember(node.callee) && !node.callee.computed && /^(load|fetch|query|execute|open)/i.test(keyName(node.callee.property))) {
        events.push({ kind: "load", line: lineOf(node) });
      }
    });
    for (let i = 0; i < events.length; i++) {
      const first = events[i];
      if (first.kind !== "check" && first.kind !== "return") continue;
      const put = events.slice(i + 1).find(e => e.kind === "put" && e.field === first.field && e.key.param === first.key.param);
      if (!put) continue;
      const between = events.slice(i + 1, events.indexOf(put));
      if (between.some(e => e.kind === "load" || e.kind === "make")) return { field: first.field, line: put.line };
      if (put.value && (put.value.type === "NewExpression" || isCall(put.value))) return { field: first.field, line: put.line };
    }
    return null;
  }

  /** The identifier a call works on directly, or null. */
  callBase(call) {
    if (!call) return null;
    const args = call.arguments || [];
    for (const arg of args) if (arg.type === "Identifier") return arg.name;
    if (isMember(call.callee) && !call.callee.computed && call.callee.object && call.callee.object.type === "Identifier") return call.callee.object.name;
    return null;
  }

  /** {field, key} when expr reads a map field under a key, or null. */
  readOf(expr, keyOf) {
    if (!expr) return null;
    while (expr.type === "TSAsExpression" || expr.type === "TSNonNullExpression") expr = expr.expression;
    if (isMember(expr) && expr.computed) {
      const field = this.thisField(expr.object);
      const key = keyOf(expr.property);
      if (field && key) return { field, key };
    }
    if (isCall(expr) && isMember(expr.callee) && !expr.callee.computed && keyName(expr.callee.property) === "get" && expr.arguments.length) {
      const field = this.thisField(expr.callee.object);
      const key = keyOf(expr.arguments[0]);
      if (field && key) return { field, key };
    }
    return null;
  }

  /** {field, key} when a test looks whether the map has the key. */
  checkOf(test, keyOf) {
    if (!test) return null;
    if (test.type === "UnaryExpression" && test.operator === "!") {
      const read = this.readOf(test.argument, keyOf);
      if (read) return read;
    }
    if (isCall(test) && isMember(test.callee) && !test.callee.computed && keyName(test.callee.property) === "has" && test.arguments.length) {
      const field = this.thisField(test.callee.object);
      const key = keyOf(test.arguments[0]);
      if (field && key) return { field, key };
    }
    if (test.type === "BinaryExpression" && (test.operator === "!=" || test.operator === "!==")) {
      const read = this.readOf(test.left, keyOf);
      if (read) return read;
    }
    return this.readOf(test, keyOf);
  }

  /** {field, key} when an assignment puts into a map field. */
  putOf(node, keyOf) {
    const left = node.left;
    if (isMember(left) && left.computed) {
      const field = this.thisField(left.object);
      const key = keyOf(left.property);
      if (field && key) return { field, key, line: lineOf(node), value: node.right };
    }
    return null;
  }

  thisField(node) {
    if (!node || node.type !== "MemberExpression" || node.computed || !node.object || node.object.type !== "ThisExpression") return null;
    const name = keyName(node.property);
    return name || null;
  }
}

module.exports = IdentityMapSign;
