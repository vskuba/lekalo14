"use strict";
// Builder: three or more methods set their own fields and give back the builder itself
// (or a changed copy), and a making method builds another object from those fields.
const { lineOf, isCall, isMember, walk, keyName } = require("../../js/signs_js.js");

class BuilderSign {
  constructor() {
    this.found = new Map(); // owner => {file, line}
  }

  read(signs, file) {
    for (const info of signs.classes.values()) {
      if (info.file !== file) continue;
      const fluent = new Map(); // method => Set of fields it sets
      for (const entry of info.methods.values()) {
        if (entry.static || !entry.node || !entry.node.body || entry.node.body.type !== "BlockStatement") continue;
        const fields = this.fluentFields(signs, info, entry);
        if (fields) fluent.set(entry.name, fields);
      }
      const immutable = this.immutableFluent(signs, info);
      for (const [name, fields] of immutable) fluent.set(name, fields);
      if (fluent.size < 3) continue;
      for (const entry of info.methods.values()) {
        if (entry.static || fluent.has(entry.name) || !entry.node || !entry.node.body) continue;
        const made = this.making(signs, info, entry, fluent);
        if (made) this.found.set(info.full, { file, line: made });
      }
    }
  }

  join(signs) {
    for (const [owner, fact] of this.found) {
      const ownerRecord = signs.byName.get(owner);
      if (ownerRecord) signs.addGroup(ownerRecord, "builder", owner, fact.file, fact.line, [owner]);
    }
  }

  /** The fields a method sets and gives back itself from, or null when it is no fluent setter. */
  fluentFields(signs, info, entry) {
    const returns = [], sets = new Set();
    signs.ownWalk(entry.node, node => {
      if (node.type === "ReturnStatement" && node.argument) returns.push(node.argument);
      if (node.type === "AssignmentExpression" && isMember(node.left)) {
        const path = this.thisPath(node.left);
        if (path) sets.add(path);
      }
      if (isCall(node) && isMember(node.callee) && !node.callee.computed && keyName(node.callee.property) === "push" &&
          isMember(node.callee.object) && node.callee.object.object.type === "ThisExpression") {
        const field = keyName(node.callee.object.property);
        if (field) sets.add(field);
      }
    });
    if (!returns.length || !returns.every(arg => arg.type === "ThisExpression") || !sets.size) return null;
    return sets;
  }

  /** Methods that return a new copy of the builder carrying a parameter: the immutable form. */
  immutableFluent(signs, info) {
    const out = new Map();
    const ownNames = new Set([...info.fields.keys(), ...info.given.keys(), ...info.set.keys(), ...info.late.keys(), ...info.created.keys()]);
    for (const entry of info.methods.values()) {
      if (entry.static || !entry.node || !entry.node.body || entry.node.body.type !== "BlockStatement") continue;
      const params = signs.methodParams(entry.node, info.file);
      const returns = [];
      signs.ownWalk(entry.node, node => { if (node.type === "ReturnStatement" && node.argument) returns.push(node.argument); });
      if (!returns.length) continue;
      let good = true;
      for (const arg of returns) {
        if (arg.type === "NewExpression" && signs.resolveName(arg.callee, info.file) === info.full &&
            arg.arguments.some(a => a.type === "Identifier" && params.has(a.name))) continue;
        if (arg.type === "ObjectExpression" && (arg.properties || []).some(p => p.type === "SpreadElement" && p.argument.type === "ThisExpression") &&
            (arg.properties || []).some(p => p.type === "ObjectProperty" && p.value && p.value.type === "Identifier" && params.has(p.value.name))) continue;
        good = false;
      }
      if (good) out.set(entry.name, ownNames);
    }
    return out;
  }

  /** The dotted path of a `this.a.b` expression, or null when it does not start at this. */
  thisPath(node) {
    const parts = [];
    let current = node;
    while (isMember(current) && !current.computed) {
      const name = keyName(current.property);
      if (!name) return null;
      parts.unshift(name);
      current = current.object;
    }
    return current.type === "ThisExpression" && parts.length ? parts.join(".") : null;
  }

  /** The line of a NewExpression that makes another object from two or more fluent fields, or null. */
  making(signs, info, entry, fluent) {
    const fluentFields = new Set();
    for (const fields of fluent.values()) for (const field of fields) fluentFields.add(field);
    const localFields = new Map(); // local name => Set of fluent fields it holds
    const madeVars = new Map(); // local name => {expr, used}
    let found = null;
    const usedOf = expr => {
      const used = new Set();
      walk(expr, node => {
        if (isMember(node)) {
          const path = this.thisPath(node);
          if (path && fluentFields.has(path)) used.add(path);
        }
        if (node.type === "Identifier" && localFields.has(node.name)) for (const field of localFields.get(node.name)) used.add(field);
      });
      return used;
    };
    const track = (name, init) => {
      if (!name || !init) return;
      const used = usedOf(init);
      if (used.size) localFields.set(name, used);
      if (init.type === "NewExpression" && this.otherClass(signs, info, init)) {
        if (used.size >= 2) found = found || lineOf(init);
        else madeVars.set(name, { expr: init, used });
      }
    };
    signs.ownWalk(entry.node, node => {
      if (found) return;
      if (node.type === "VariableDeclarator" && node.id && node.id.type === "Identifier" && node.init) track(node.id.name, node.init);
      else if (node.type === "AssignmentExpression" && node.operator === "=" && node.left && node.left.type === "Identifier") track(node.left.name, node.right);
      else if (node.type === "AssignmentExpression" && node.operator === "=" && isMember(node.left) && node.left.object && node.left.object.type === "Identifier" && madeVars.has(node.left.object.name)) {
        const made = madeVars.get(node.left.object.name);
        for (const field of usedOf(node.right)) made.used.add(field);
        if (made.used.size >= 2) found = lineOf(made.expr);
      } else if (isCall(node) && isMember(node.callee) && node.callee.object && node.callee.object.type === "Identifier" && madeVars.has(node.callee.object.name)) {
        const made = madeVars.get(node.callee.object.name);
        for (const arg of node.arguments) for (const field of usedOf(arg)) made.used.add(field);
        if (made.used.size >= 2) found = lineOf(made.expr);
      } else if (node.type === "ReturnStatement" && node.argument && node.argument.type === "NewExpression" && this.otherClass(signs, info, node.argument)) {
        if (usedOf(node.argument).size >= 2) found = lineOf(node.argument);
      } else if (node.type === "ReturnStatement" && node.argument && node.argument.type === "Identifier" && madeVars.has(node.argument.name)) {
        if (madeVars.get(node.argument.name).used.size >= 2) found = lineOf(madeVars.get(node.argument.name).expr);
      } else if (node.type === "ReturnStatement" && node.argument && isMember(node.argument) && !node.argument.computed &&
          node.argument.object.type === "ThisExpression" && info.created.has(keyName(node.argument.property))) {
        // the product was made in the constructor and the setters filled it field by field
        const prefix = keyName(node.argument.property) + ".";
        if ([...fluentFields].filter(path => path.startsWith(prefix)).length >= 2) found = lineOf(node.argument);
      }
    });
    return found;
  }

  /** Whether a NewExpression makes a class other than the builder, its parent or an iterable. */
  otherClass(signs, info, expr) {
    const name = signs.newType(expr, info.file);
    if (!name || name === info.full) return false;
    const made = signs.classes.get(name);
    if (made && made.symbolMethods.some(one => one.name === "iterator")) return false;
    return !signs.above(info.full).includes(name);
  }
}

module.exports = BuilderSign;
