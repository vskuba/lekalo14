"use strict";
// Abstract Factory: every abstract method of a contract makes an object, of two or
// more kinds; two or more classes answer for it, each with its own made classes.
const { lineOf, isCall, isMember, walk, keyName } = require("../../js/signs_js.js");

class AbstractFactorySign {
  constructor() {
    this.facts = new Map(); // full => {file, parents, methods: Map name => {made, line}}
  }

  read(signs, file) {
    for (const info of signs.classes.values()) {
      if (info.file !== file || info.record.kind !== "class") continue;
      const methods = new Map();
      for (const entry of info.methods.values()) {
        if (entry.static || !entry.node || !entry.node.body) continue;
        const made = this.madeFrom(signs, info, entry, file);
        if (made) methods.set(entry.name, made);
      }
      this.facts.set(info.full, {
        file, parents: [...(info.ext || []), ...(info.impl || [])], methods,
      });
    }
  }

  join(signs) {
    const done = new Set();
    for (const [full, fact] of this.facts) {
      for (const parent of fact.parents) {
        if (done.has(parent)) continue;
        done.add(parent);
        const kind = signs.contractKind(parent);
        if (kind !== "interface" && kind !== "abstract") continue;
        const returns = this.contractReturns(signs, parent);
        if (!returns || returns.size < 2) continue;
        const makers = [];
        for (const [maker, makerFact] of this.facts) {
          if (!makerFact.parents.includes(parent)) continue;
          const made = new Map(); // contract method => made class
          for (const method of returns.keys()) {
            const one = makerFact.methods.get(method);
            if (one) made.set(method, one);
          }
          if (made.size >= 2 && new Set([...made.values()].map(m => m.made)).size >= 2) makers.push({ maker, made });
        }
        if (makers.length < 2) continue;
        const seenMade = new Set();
        let ok = true, line = Infinity;
        for (const { made } of makers) {
          for (const one of made.values()) {
            if (seenMade.has(one.made)) { ok = false; }
            seenMade.add(one.made);
            line = Math.min(line, one.line);
          }
        }
        if (!ok) continue;
        const ownerRecord = signs.byName.get(parent) || signs.byName.get(makers[0].maker);
        if (!ownerRecord) continue;
        const contractFile = signs.declOf(parent)?.file || ownerRecord.file;
        signs.addGroup(ownerRecord, "abstract_factory", parent, contractFile, line, [parent, ...makers.map(m => m.maker)]);
      }
    }
  }

  /** The return classes of a contract's own methods, or null when not every method makes an object. */
  contractReturns(signs, parent) {
    const found = this.declOf(signs, parent);
    if (!found) return null;
    const { decl } = found;
    const out = new Map();
    if (decl.kind === "interface") {
      const info = this.interfaceMethods(signs, decl);
      if (!info.size) return null;
      for (const [name, returnType] of info) {
        const made = this.returnClassFrom(signs, returnType, found.file);
        if (!made) return null;
        out.set(name, made);
      }
      return out;
    }
    if (decl.kind === "class") {
      const info = signs.classes.get(parent);
      if (!info) return null;
      for (const entry of info.methods.values()) {
        if (!signs.isAbstractEntry(entry)) continue;
        const made = this.returnClassName(signs, entry, found.file);
        if (!made) return null;
        out.set(entry.name, made);
      }
      return out.size ? out : null;
    }
    return null;
  }

  declOf(signs, full) {
    return signs.declOf(full);
  }

  /** Interface method names and their return-type annotations. */
  interfaceMethods(signs, decl) {
    const out = new Map();
    for (const member of decl.node.body.body || []) {
      if (member.type === "TSMethodSignature") out.set(keyName(member.key), member.returnType || null);
      else if (member.type === "TSPropertySignature" && member.typeAnnotation && member.typeAnnotation.typeAnnotation &&
          member.typeAnnotation.typeAnnotation.type === "TSFunctionType") out.set(keyName(member.key), null);
    }
    return out;
  }

  returnClassFrom(signs, returnType, file) {
    if (!returnType) return null;
    const node = returnType.type === "TSTypeAnnotation" ? returnType.typeAnnotation : returnType;
    if (!node) return null;
    if (node.type === "TSTypeReference") return signs.resolveName(node.typeName, file);
    if (node.type === "TSUnionType") {
      const refs = node.types.filter(t => t.type === "TSTypeReference");
      if (refs.length === 1 && node.types.every(t => t.type === "TSTypeReference" || ["TSNullKeyword", "TSUndefinedKeyword", "TSVoidKeyword"].includes(t.type)))
        return signs.resolveName(refs[0].typeName, file);
    }
    return null;
  }

  /** The class a method makes, returning it directly or through a made variable. */
  madeFrom(signs, info, entry, file) {
    const madeVars = new Map();
    let found = null;
    signs.ownWalk(entry.node, node => {
      if (found) return;
      if (node.type === "VariableDeclarator" && node.id && node.id.type === "Identifier" && node.init && node.init.type === "NewExpression") {
        const made = signs.newType(node.init, file);
        if (made) madeVars.set(node.id.name, { made, line: lineOf(node.init) });
      }
      if (node.type === "AssignmentExpression" && node.operator === "=" && node.left && node.left.type === "Identifier" && node.right.type === "NewExpression") {
        const made = signs.newType(node.right, file);
        if (made) madeVars.set(node.left.name, { made, line: lineOf(node.right) });
      }
      if (node.type === "ReturnStatement" && node.argument) {
        if (node.argument.type === "NewExpression") {
          const made = signs.newType(node.argument, file);
          if (made) found = { made, line: lineOf(node.argument) };
        } else if (node.argument.type === "Identifier" && madeVars.has(node.argument.name)) {
          found = madeVars.get(node.argument.name);
        }
      }
    });
    return found;
  }
  /** The class a method's answer is declared to be, unwrapping a nullable union, or null. */
  returnClassName(signs, entry, file) {
    if (!entry || !entry.node || !entry.node.returnType) return null;
    const node = entry.node.returnType.type === "TSTypeAnnotation" ? entry.node.returnType.typeAnnotation : entry.node.returnType;
    if (!node) return null;
    if (node.type === "TSTypeReference") return signs.resolveName(node.typeName, file);
    if (node.type === "TSUnionType") {
      const refs = node.types.filter(t => t.type === "TSTypeReference");
      if (refs.length === 1 && node.types.every(t => t.type === "TSTypeReference" || ["TSNullKeyword", "TSUndefinedKeyword", "TSVoidKeyword"].includes(t.type)))
        return signs.resolveName(refs[0].typeName, file);
    }
    return null;
  }
}

module.exports = AbstractFactorySign;
