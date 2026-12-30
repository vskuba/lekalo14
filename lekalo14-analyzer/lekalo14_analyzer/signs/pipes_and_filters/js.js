"use strict";
// Pipes and Filters: three or more functions of the project take the same data one
// after another and give it back.
const { lineOf, isCall, isMember, isFunction, walk, keyName, moduleOf } = require("../../js/signs_js.js");

class PipesAndFiltersSign {
  constructor() {
    this.known = null;
    this.rows = []; // {file, line, name, parts}
  }

  read(signs, file) {
    if (!this.known) this.known = this.knownPipes(signs);
    const known = this.known;
    const tree = signs.asts.get(file);
    if (!tree) return;
    const module = moduleOf(file);
    const moduleFns = this.moduleFunctions(signs, file);
    const readBody = (body, local, home, fullName, startLine) => {
      const names = new Set(local.keys());
      const own = call => {
        if (!isCall(call)) return null;
        if (call.callee.type === "Identifier") return names.has(call.callee.name) ? local.get(call.callee.name) : null;
        if (isMember(call.callee) && !call.callee.computed && call.callee.object.type === "ThisExpression") {
          const n = keyName(call.callee.property);
          return n && names.has(n) ? local.get(n) : null;
        }
        return null;
      };
      const called = call => {
        const mine = own(call);
        if (mine) return mine;
        if (isCall(call) && call.callee && (call.callee.type === "Identifier" || isMember(call.callee)))
          return signs.resolveName(call.callee, file);
        return null;
      };
      const through = (call, variable) => {
        if (!isCall(call)) return [];
        const given = call.arguments || [];
        const inner = given.filter(a => isCall(a) && through(a, variable).length);
        const mine = called(call);
        if (!mine) return [];
        const takes = inner.length || given.some(a => a.type === "Identifier" && a.name === variable);
        if (!takes) return [];
        return (inner.length ? through(inner[0], variable) : []).concat([mine]);
      };
      const kept = new Map();
      const changed = new Map();
      const add = (map, name, values) => {
        if (!name || !values.length) return;
        if (!map.has(name)) map.set(name, []);
        map.get(name).push(...values);
      };
      const read = steps => {
        for (const step of steps) {
          if (step.type === "IfStatement" && !step.alternate) {
            const body = step.consequent.type === "BlockStatement" ? step.consequent.body : [step.consequent];
            const last = body[body.length - 1];
            if (last && !["ReturnStatement", "ContinueStatement", "BreakStatement", "ThrowStatement"].includes(last.type)) read(body);
          } else if (step.type === "ExpressionStatement" && step.expression.type === "AssignmentExpression" && step.expression.operator === "=" &&
                     step.expression.left.type === "Identifier") {
            add(kept, step.expression.left.name, through(step.expression.right, step.expression.left.name));
          } else if (step.type === "ExpressionStatement" && isCall(step.expression) && step.expression.arguments.length &&
                     step.expression.arguments[0].type === "Identifier") {
            const mine = called(step.expression);
            if (mine) add(changed, step.expression.arguments[0].name, [mine]);
          }
        }
      };
      read(body.type === "BlockStatement" ? body.body : [body]);
      for (const [name, steps] of kept) {
        if (new Set(steps).size < 2) continue;
        const all = [...new Set([...steps, ...(changed.get(name) || [])])];
        const parts = new Set(all.filter(one => known.has(one) && one !== fullName));
        if (parts.size >= 3) this.rows.push({ file, line: startLine, name: fullName, parts: [...parts].sort() });
      }
    };
    // module-level functions
    const moduleLocal = new Map(moduleFns);
    for (const raw of tree.body) {
      let s = raw;
      if ((s.type === "ExportNamedDeclaration" || s.type === "ExportDefaultDeclaration") && s.declaration) s = s.declaration;
      if (s.type === "FunctionDeclaration" && s.id) readBody(s.body, moduleLocal, module, moduleLocal.get(s.id.name), lineOf(s));
      else if (s.type === "VariableDeclaration") {
        for (const v of s.declarations)
          if (v.id.type === "Identifier" && v.init && isFunction(v.init)) readBody(v.init.body, moduleLocal, module, moduleLocal.get(v.id.name), lineOf(v.init));
      }
    }
    // class methods
    for (const info of signs.classes.values()) {
      if (info.file !== file) continue;
      const local = new Map();
      for (const m of info.methods.values()) local.set(m.name, info.full + "." + m.name);
      for (const m of info.methods.values()) {
        if (!m.node || m.noBody || !m.node.body) continue;
        readBody(m.node.body, local, info.full, info.full + "." + m.name, lineOf(m.node));
      }
    }
  }

  join(signs) {
    for (const row of this.rows) {
      const owner = signs.ownerOf(row.file);
      if (owner) signs.addGroup(owner, "pipes_and_filters", row.name, row.file, row.line, row.parts);
    }
  }

  /** Function declarations and functions kept in module variables. */
  moduleFunctions(signs, file) {
    const out = new Map();
    const tree = signs.asts.get(file);
    if (!tree) return out;
    for (const raw of tree.body) {
      let s = raw;
      if ((s.type === "ExportNamedDeclaration" || s.type === "ExportDefaultDeclaration") && s.declaration) s = s.declaration;
      if (s.type === "FunctionDeclaration" && s.id) out.set(s.id.name, moduleOf(file) + "." + s.id.name);
      else if (s.type === "VariableDeclaration") {
        for (const v of s.declarations)
          if (v.id.type === "Identifier" && v.init && isFunction(v.init)) out.set(v.id.name, moduleOf(file) + "." + v.id.name);
      }
    }
    return out;
  }

  knownPipes(signs) {
    const out = signs.knownParts();
    for (const info of signs.classes.values())
      for (const name of info.methods.keys()) if (name !== "constructor") out.add(info.full + "." + name);
    return out;
  }
}

module.exports = PipesAndFiltersSign;
