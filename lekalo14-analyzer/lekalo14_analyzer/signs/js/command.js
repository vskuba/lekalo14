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
    for (const [contract, run] of contracts) {
      const impls = new Set();
      for (const [full, fact] of this.classes) {
        if (fact.parents.includes(contract) && fact.ctorParams >= 1 && fact.methods.has(run)) impls.add(full);
      }
      if (impls.size < 2) continue;
      const invokers = new Set();
      let line = Infinity;
      for (const [full, fact] of this.classes) {
        if (impls.has(full) || full === contract) continue;
        for (const facts of fact.methods.values()) {
          const hit = facts.invokes(run, contract);
          if (hit) { invokers.add(full); line = Math.min(line, hit.line); break; }
        }
      }
      if (!invokers.size) continue;
      const ownerRecord = signs.byName.get(contract) || signs.byName.get([...impls][0]);
      if (!ownerRecord) continue;
      const contractFile = signs.declOf(contract)?.file || ownerRecord.file;
      signs.addGroup(ownerRecord, "command", contract, contractFile, line, [contract, ...impls, ...invokers]);
    }
  }

  /** Facts of one method: which kept fields it runs, and by what shape. */
  methodFacts(signs, info, entry, file) {
    const params = signs.methodParams(entry.node, file);
    const paramNames = new Set(params.keys());
    const fieldType = field => {
      const type = signs.fieldTypeInfo(info, field);
      if (type.list && type.element) return { contract: type.element, list: true };
      if (type.name) return { contract: type.name, list: false };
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
        if (hit.direct && type && !type.list && type.contract === contract) return hit;
        return null;
      },
    };
  }
}

module.exports = CommandSign;
