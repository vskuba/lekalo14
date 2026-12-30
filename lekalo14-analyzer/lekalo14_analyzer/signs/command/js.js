"use strict";
// Command: an invoker keeps objects answering for a one-method contract; it runs
// all of them in a loop or one after another, or runs a kept one without parameters.
const { lineOf, isCall, isMember, walk, keyName } = require("../../js/signs_js.js");

class CommandSign {
  constructor() {
    this.classes = new Map(); // full => {file, parents, methods: Map name => facts}
  }

  read(signs, file) {
    for (const info of signs.classes.values()) {
      if (info.file !== file) continue;
      const methods = new Map();
      for (const entry of info.methods.values()) {
        if (entry.static || !entry.node || !entry.node.body) continue;
        methods.set(entry.name, this.methodFacts(signs, info, entry, file));
      }
      this.classes.set(info.full, {
        file, parents: [...(info.ext || []), ...(info.impl || [])],
        ctorParams: (info.ctor && info.ctor.params) ? info.ctor.params.length : 0,
        methods,
      });
    }
  }

  join(signs) {
    // contracts with exactly one abstract method
    const contracts = new Map(); // full => run method name
    for (const file of signs.asts.keys()) {
      for (const decl of [...(signs.decls.get(file) || new Map()).values()]) {
        if (decl.kind !== "interface" && decl.kind !== "class") continue;
        const abstract = signs.abstractMethods(decl.full);
        if (abstract.size === 1) contracts.set(decl.full, [...abstract][0]);
      }
    }
    let shapes = new Map();
    for (const [full, fact] of this.classes) {
      if (fact.ctorParams < 1) continue;
      for (const name of fact.methods.keys()) {
        if (!shapes.has(name)) shapes.set(name, new Map());
        shapes.get(name).set(fact.file, (shapes.get(name).get(fact.file) || new Set()));
        shapes.get(name).get(fact.file).add(full);
      }
    }
    // a shape needs two impls in one file, not across a whole project
    const shapes2 = new Map();
    for (const [run, byFile] of shapes) for (const [file, owners] of byFile) if (owners.size >= 2) shapes2.set(run + "::" + file, owners);
    shapes = shapes2;
    for (const [key, owners] of shapes) { const run = key.split("::")[0]; if (owners.size >= 2 && ![...contracts.values()].includes(run)) contracts.set(key, run); }
    for (const [contract, run] of contracts) {
      const impls = new Set();
      const shapeOwners = !this.classes.has(contract) ? [...shapes.entries()].find(([key]) => key.startsWith(run + "::"))?.[1] : null;
      for (const [full, fact] of this.classes) {
        if (full !== contract && fact.ctorParams >= 1 && fact.methods.has(run) && this.callsOtherField(signs, full, run) &&
            (!shapeOwners || shapeOwners.has(full))) impls.add(full);
      }
      if (impls.size < 2) continue;
      const invokers = new Set();
      let line = Infinity;
      for (const [full, fact] of this.classes) {
        if (impls.has(full) || full === contract) continue;
        const shapeForm = !this.classes.has(contract);
        if (shapeForm && !shapeOwners) continue;
        if (shapeForm) { const ownerFile = [...shapeOwners][0] ? this.classes.get([...shapeOwners][0]).file : null; if (ownerFile && fact.file !== ownerFile) continue; }
        for (const facts of fact.methods.values()) {
          const hit = facts.invokes(run, contract);
          if (hit) { invokers.add(full); line = Math.min(line, hit.line); break; }
        }
      }
      if (!invokers.size) continue;
      const ownerRecord = signs.byName.get(contract) || signs.byName.get([...impls][0]);
      const groupName = contract.includes("::") ? run : contract;
      if (!ownerRecord) continue;
      const contractFile = signs.declOf(contract)?.file || ownerRecord.file;
      signs.addGroup(ownerRecord, "command", groupName, contractFile, line, [groupName, ...impls, ...invokers]);
    }
  }

  /** Whether the run method calls a kept field's other method (the receiver's work), or does its own work. */
  callsOtherField(signs, full, run) {
    const info = signs.classes.get(full);
    const entry = info && info.methods.get(run);
    if (!entry || !entry.node || !entry.node.body) return false;
    let found = false, work = false;
    signs.ownWalk(entry.node, node => {
      if (node.type === "CallExpression") work = true;
      if (isCall(node) && isMember(node.callee) && !node.callee.computed && signs.thisFieldName(node.callee.object) &&
          keyName(node.callee.property) !== run) found = true;
    });
    return found || (work && !this.onlyPassThrough(entry.node, run));
  }

  /** Whether the body is one bare call of the same run on a field, nothing else. */
  onlyPassThrough(node, run) {
    const body = node.body && node.body.body;
    if (!body || body.length !== 1) return false;
    const statement = body[0];
    return statement.type === "ExpressionStatement" && isCall(statement.expression) && isMember(statement.expression.callee) &&
        !statement.expression.callee.computed && keyName(statement.expression.callee.property) === run &&
        isMember(statement.expression.callee.object) && !statement.expression.callee.object.computed &&
        statement.expression.callee.object.object.type === "ThisExpression";
  }

  /** Facts of one method: which kept fields it runs, and by what shape. */
  methodFacts(signs, info, entry, file) {
    const params = signs.methodParams(entry.node, file);
    const paramNames = new Set(params.keys());
    const fieldType = field => {
      const type = signs.fieldTypeInfo(info, field);
      if (type.list && type.element) return { contract: type.element, list: true };
      if (type.name) return { contract: type.name, list: false };
      if (info.given.has(field)) return { contract: null, list: false }; // given from outside, untyped
      return null;
    };
    const runs = new Map(); // run method => {field, line, loop, direct}
    const locals = new Map(); // local => {kind: "field"|"shift", field}
    const consider = call => {
      if (!isCall(call) || !isMember(call.callee) || call.callee.computed) return;
      const receiver = call.callee.object;
      const method = keyName(call.callee.property);
      if (!method) return;
      let field = null, loop = false, direct = false;
      if (signs.thisFieldName(receiver)) {
        field = signs.thisFieldName(receiver);
        direct = call.parent && call.parent.type === "ExpressionStatement" && call.parent.expression === call && !call.arguments.length;
      } else if (receiver.type === "Identifier" && locals.has(receiver.name)) {
        const local = locals.get(receiver.name);
        if (local.kind === "field" || local.kind === "shift") { field = local.field; loop = true; }
      }
      if (!field || runs.has(method)) return;
      runs.set(method, { field, line: lineOf(call), loop, direct });
    };
    signs.ownWalk(entry.node, node => {
      if (node.type === "VariableDeclarator" && node.id && node.id.type === "Identifier" && node.init) {
        const field = signs.thisFieldName(node.init);
        if (field) locals.set(node.id.name, { kind: "field", field });
        if (isCall(node.init) && isMember(node.init.callee) && !node.init.callee.computed && ["shift", "pop", "values"].includes(keyName(node.init.callee.property))) {
          const f = signs.thisFieldName(node.init.callee.object);
          if (f) locals.set(node.id.name, { kind: "shift", field: f });
        }
      }
      if (node.type === "AssignmentExpression" && node.operator === "=" && node.left && node.left.type === "Identifier") {
        const field = signs.thisFieldName(node.right);
        if (field) locals.set(node.left.name, { kind: "field", field });
        if (isCall(node.right) && isMember(node.right.callee) && !node.right.callee.computed && ["shift", "pop"].includes(keyName(node.right.callee.property))) {
          const f = signs.thisFieldName(node.right.callee.object);
          if (f) locals.set(node.left.name, { kind: "shift", field: f });
        }
      }
      if (node.type === "ForOfStatement") {
        const declared = node.left && node.left.type === "VariableDeclaration"
            ? node.left.declarations.find(d => d.id && d.id.type === "Identifier") : null;
        const name = declared ? declared.id.name : node.left && node.left.type === "Identifier" ? node.left.name : null;
        if (!name) return;
        const source = node.right;
        let field = signs.thisFieldName(source);
        if (isCall(source) && isMember(source.callee) && !source.callee.computed && keyName(source.callee.property) === "values") field = signs.thisFieldName(source.callee.object);
        if (field) locals.set(name, { kind: "field", field });
      }
      if (node.type === "CallExpression") consider(node);
    });
    return {
      invokes(run, contract) {
        const hit = runs.get(run);
        if (!hit) return null;
        const type = fieldType(hit.field);
        if (hit.loop) return type && (type.list ? type.contract === contract : type.contract === contract) ? hit : null;
        if (hit.direct && type && !type.list && (type.contract === contract || type.contract === null)) return hit;
        return null;
      },
    };
  }
}

module.exports = CommandSign;
