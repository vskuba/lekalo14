"use strict";
// Null Object: a class writes all abstract methods of a contract, each empty or
// giving a neutral value; a sibling writes the same methods with work.
const { lineOf, isCall, isMember, walk, keyName, propName } = require("../../js/signs_js.js");

class NullObjectSign {
  constructor() {
    this.classes = new Map(); // full => {file, parents, methods: Map name => {neutral, line}}
  }

  read(signs, file) {
    for (const info of signs.classes.values()) {
      if (info.file !== file) continue;
      const methods = new Map();
      for (const entry of info.methods.values()) {
        if (entry.static || !entry.node || !entry.node.body || entry.node.body.type !== "BlockStatement") continue;
        const neutral = this.neutral(entry.node, signs, file);
        methods.set(entry.name, { neutral, hasReturn: entry.node.body.body.some(s => s.type === "ReturnStatement" && s.argument), line: lineOf(entry.node) });
      }
      this.classes.set(info.full, {
        file, parents: [...(info.ext || []), ...(info.impl || [])], methods,
        fields: new Map([...(info.fields || new Map()).entries()].filter(([, one]) => !one.static).map(([name, one]) => [name, one])),
        given: new Map(info.given || new Map()),
        set: new Map(info.set || new Map()),
        late: new Map(info.late || new Map()),
      });
    }
  }

  join(signs) {
    // plain JavaScript has no contract to write down: the shape is the shared method name
    const shapes = new Map();
    for (const [full, fact] of this.classes) {
      if (!fact.methods.size || fact.parents.length || signs.classes.get(full)?.record?.kind === "abstract" || /[/\\](tests?|specs?)[/\\]/i.test(fact.file) || /\.(spec|test)\.(ts|js|mjs|cjs)$/i.test(fact.file)) continue;
      if (this.holdsData(signs, fact, fact.parents)) continue; // a shape has no contract to ask for a constant
      if (fact.methods.size !== 1) continue; // a single-method class only
      for (const [name, one] of fact.methods) {
        if (!one.neutral || !one.hasReturn) continue;
        if (!shapes.has(name)) shapes.set(name, []);
        shapes.get(name).push(full);
      }
    }
    for (const [run, owners] of shapes) {
      if (!owners.length) continue;
      const work = [...this.classes.entries()].some(([other, fact]) => !owners.includes(other) && fact.file === this.classes.get(owners[0]).file && fact.methods.has(run) && fact.methods.get(run).neutral !== true);
      if (!work) continue;
      for (const full of owners) {
        const fact = this.classes.get(full);
        const other = [...this.classes.entries()].some(([o, fact]) => o !== full && fact.file === this.classes.get(full).file && fact.methods.has(run) && fact.methods.get(run).neutral !== true);
        if (!other) continue;
        const ownerRecord = signs.byName.get(full);
        if (ownerRecord) signs.addGroup(ownerRecord, "null_object", run, fact.file, Math.min(...[...fact.methods.values()].filter(m => m.neutral).map(m => m.line)), [full]);
        break;
      }
    }
    for (const [full, fact] of this.classes) {
      if (!fact.methods.size || /[/\\](tests?|specs?)[/\\]/i.test(fact.file) || /\.(spec|test)\.(ts|js|mjs|cjs)$/i.test(fact.file)) continue;
      for (const parent of fact.parents) {
        const kind = signs.contractKind(parent);
        if (kind !== "interface" && kind !== "abstract") continue;
        const abstract = signs.abstractMethods(parent);
        if (!abstract.size || !this.allNeutral(fact, abstract) || this.holdsData(signs, fact, [parent])) continue;
        if (this.inheritsWork(signs, full, parent)) continue;
        const sibling = [...this.classes.entries()].some(([other, otherFact]) =>
            other !== full && otherFact.parents.includes(parent) && this.workFor(otherFact, abstract));
        if (!sibling) continue;
        const ownerRecord = signs.byName.get(full);
        if (ownerRecord) signs.addGroup(ownerRecord, "null_object", parent, fact.file, Math.min(...[...fact.methods.values()].filter(m => m.neutral).map(m => m.line)), [parent, full]);
      }
    }
  }

  /** A stand-in holds no data of its own: no instance field, or only a neutral constant the contract itself asks for. */
  holdsData(signs, fact, parents) {
    const names = new Set([...(fact.fields || new Map()).keys(), ...(fact.given || new Map()).keys(),
      ...(fact.set || new Map()).keys(), ...(fact.late || new Map()).keys()]);
    for (const name of names) {
      const field = fact.fields.get(name);
      if (field && field.value && this.neutralValue(field.value)) {
        const asked = parents.some(parent => this.contractAsks(signs, parent, name));
        if (asked) continue;
      }
      return true;
    }
    return false;
  }

  contractAsks(signs, parent, name) {
    const seen = new Set();
    const queue = [parent];
    while (queue.length) {
      const one = queue.shift();
      if (seen.has(one)) continue;
      seen.add(one);
      const found = signs.declOf(one);
      if (found && found.decl.kind === "interface") {
        for (const member of found.decl.node.body?.body || []) {
          if (member.type === "TSPropertySignature" && propName(member.key) === name) return true;
        }
      }
      const info = signs.classes.get(one);
      if (info) for (const [fieldName, field] of info.fields) if (fieldName === name && !field.static) return true;
      queue.push(...signs.above(one));
    }
    return false;
  }

  neutralValue(node) {
    if (!node) return false;
    if (node.type === "NullLiteral" || node.type === "BooleanLiteral" && !node.value ||
        node.type === "NumericLiteral" && node.value === 0 || node.type === "StringLiteral" && node.value === "" ||
        node.type === "ArrayExpression" && !node.elements.length || node.type === "ObjectExpression" && !node.properties.length)
      return true;
    if (node.type === "Identifier" && node.name === "undefined") return true;
    return false;
  }

  /** Every abstract method is written, and every written method is neutral. */
  allNeutral(fact, abstract) {
    for (const name of abstract) if (!fact.methods.has(name) || !fact.methods.get(name).neutral) return false;
    for (const [, one] of fact.methods) if (!one.neutral) return false;
    return true;
  }

  /** A sibling writes the same abstract methods with work (not neutral). */
  workFor(other, abstract) {
    return [...abstract].some(name => other.methods.has(name) && !other.methods.get(name).neutral);
  }

  /** Whether the parent or an ancestor has a ready method doing something. */
  inheritsWork(signs, full, parent) {
    const seen = new Set();
    const queue = [...signs.above(full), parent];
    while (queue.length) {
      const name = queue.shift();
      if (seen.has(name)) continue;
      seen.add(name);
      const info = signs.classes.get(name);
      if (!info) continue;
      for (const entry of info.methods.values()) {
        if (entry.static || !entry.node || !entry.node.body) continue;
        if (signs.isAbstractEntry(entry)) continue;
        const neutral = this.neutral(entry.node, signs, name);
        if (neutral === false) return true;
      }
      queue.push(...(info.ext || []), ...(info.impl || []));
    }
    return false;
  }

  /**
   * true when the method is neutral (empty, or a single neutral return), false when it
   * does work, null when it cannot be told (nested blocks, more than one statement).
   */
  neutral(node, signs, file) {
    const body = node.body;
    if (!body || body.type !== "BlockStatement") return null;
    if (!body.body.length) return true;
    if (body.body.length !== 1 || body.body[0].type !== "ReturnStatement") return null;
    const arg = body.body[0].argument;
    if (!arg) return true; // bare return
    if (arg.type === "ThisExpression") return true;
    if (arg.type === "NullLiteral" || arg.type === "BooleanLiteral" && !arg.value ||
        arg.type === "NumericLiteral" && arg.value === 0 || arg.type === "StringLiteral" && arg.value === "" ||
        arg.type === "ArrayExpression" && !arg.elements.length || arg.type === "ObjectExpression" && !arg.properties.length)
      return true;
    if (arg.type === "Identifier" && arg.name === "undefined") return true;
    return false;
  }
}

module.exports = NullObjectSign;
