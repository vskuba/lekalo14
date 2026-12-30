"use strict";
// Adapter: a class answers for a contract of this project and keeps exactly one foreign
// object; at least half of the written contract methods hand the work over to it.
const { lineOf, isCall, isMember, walk, keyName } = require("../../js/signs_js.js");

class AdapterSign {
  constructor() {
    this.classes = new Map(); // full => {file, parents, fields, methods}
  }

  read(signs, file) {
    for (const info of signs.classes.values()) {
      if (info.file !== file) continue;
      const fields = new Map();
      for (const field of this.fieldNames(signs, info)) fields.set(field, this.fieldKind(signs, info, field, file));
      const methods = new Map();
      for (const entry of info.methods.values()) {
        if (entry.static || !entry.node || !entry.node.body) continue;
        methods.set(entry.name, this.methodFacts(signs, info, entry, file));
      }
      this.classes.set(info.full, {
        file, parents: [...(info.ext || []), ...(info.impl || [])], fields, methods,
      });
    }
  }

  join(signs) {
    const byParent = new Map(); // parent => {parts, line, owner}
    for (const [full, fact] of this.classes) {
      const objectFields = [...fact.fields.entries()].filter(([, f]) => f.kind === "object");
      if (objectFields.length !== 1 || [...fact.fields.values()].some(f => f.kind === "unknown")) continue;
      const [keptField, kept] = objectFields[0];
      if (kept.collection || !kept.type || signs.isProjectType(kept.type) || !kept.imported || this.excludedType(kept.type)) continue;
      if (signs.above(full).includes(kept.type)) continue; // the kept object is the parent, not foreign
      for (const parent of fact.parents) {
        const kind = signs.contractKind(parent);
        if (kind !== "interface" && kind !== "abstract") continue;
        const contract = this.contractOf(signs, parent);
        const written = [...contract].filter(name => fact.methods.has(name));
        if (!written.length) continue;
        const hands = written.filter(name => fact.methods.get(name).handField === keptField);
        if (!hands.length || 2 * hands.length < written.length) continue;
        const line = Math.min(...hands.map(name => fact.methods.get(name).handLine));
        if (!byParent.has(parent)) byParent.set(parent, { parts: new Set(), line, owner: full, file: fact.file });
        const one = byParent.get(parent);
        one.parts.add(full);
        if (line < one.line) { one.line = line; one.owner = full; one.file = fact.file; }
      }
    }
    for (const [parent, one] of byParent) {
      const ownerRecord = signs.byName.get(one.owner);
      if (ownerRecord) signs.addGroup(ownerRecord, "adapter", parent, one.file, one.line, [...one.parts]);
    }
  }

  /** Every field name a class writes, including undeclared ones set in the constructor. */
  fieldNames(signs, info) {
    const out = new Set([...info.fields.keys(), ...info.given.keys(), ...info.set.keys(), ...info.late.keys(), ...info.created.keys()]);
    const collect = node => {
      if (!node || !node.body) return;
      walk(node.body, n => {
        if (n.type === "AssignmentExpression") {
          const field = signs.thisFieldName(n.left);
          if (field) out.add(field);
        }
      });
    };
    collect(info.ctor);
    for (const entry of info.methods.values()) collect(entry.node);
    return out;
  }

  /** {kind: "object" | "plain" | "unknown", type, collection, imported} for a field. */
  fieldKind(signs, info, field, file) {
    const declared0 = info.fields.get(field);
    if (declared0 && declared0.value && declared0.value.type === "NewExpression") return { kind: "made", type: null, collection: false, imported: false };
    const type = signs.fieldTypeInfo(info, field);
    if (type.list) {
      if (type.element && signs.isPlainName(type.element)) return { kind: "plain", type: null, collection: true, imported: false };
      if (type.element) return { kind: "object", type: type.element, collection: true, imported: signs.importedType(file, type.element) };
      return { kind: "unknown", type: null, collection: true, imported: false };
    }
    if (type.name) {
      if (signs.isPlainName(type.name)) return { kind: "plain", type: null, collection: false, imported: false };
      return { kind: "object", type: type.name, collection: false, imported: signs.importedType(file, type.name) };
    }
    if (type.func) return { kind: "object", type: null, collection: false, imported: false };
    // no type written: what was given to the field decides
    const declared = info.fields.get(field);
    const inits = [];
    if (declared && declared.value) inits.push(declared.value);
    const collect = node => {
      if (!node || !node.body) return;
      walk(node.body, n => {
        if (n.type === "AssignmentExpression" && n.operator === "=" && signs.thisFieldName(n.left) === field) inits.push(n.right);
      });
    };
    collect(info.ctor);
    for (const entry of info.methods.values()) collect(entry.node);
    let kind = "unknown", typeName = null;
    for (const init of inits) {
      if (init.type === "NewExpression") { kind = "object"; typeName = signs.newType(init, file); break; }
      if (["StringLiteral", "NumericLiteral", "BooleanLiteral", "NullLiteral", "TemplateLiteral", "ArrayExpression", "ObjectExpression"].includes(init.type)) { kind = "plain"; break; }
      if (init.type === "Identifier") {
        const param = this.paramOf(info, init.name, file);
        if (param && !signs.isPlainName(param)) { kind = "object"; typeName = param; }
        else if (param) kind = "plain";
      }
    }
    return { kind, type: typeName, collection: false, imported: typeName ? signs.importedType(file, typeName) : false };
  }

  /** The declared type of a constructor parameter by name, or null. */
  paramOf(info, name, file) {
    if (!info.ctor) return null;
    const params = info.params || new Map();
    const entry = params.get(name);
    return entry && entry.type && entry.type.name ? entry.type.name : null;
  }

  /** The facts of one method: whether a contract call hands over to the kept field. */
  methodFacts(signs, info, entry, file) {
    const params = signs.methodParams(entry.node, file);
    const paramNames = new Set(params.keys());
    const aliases = new Map(); // local => field
    const locals = new Map(); // local => initializer expression
    const returns = [];
    const held = new Map(); // local => call node that made it
    const put = (name, init) => {
      if (!name || !init || locals.has(name)) return;
      locals.set(name, init);
      const field = signs.thisFieldName(init);
      if (field) aliases.set(name, field);
      if (isCall(init)) held.set(name, init);
    };
    signs.ownWalk(entry.node, node => {
      if (node.type === "VariableDeclarator" && node.id && node.id.type === "Identifier" && node.init) put(node.id.name, node.init);
      else if (node.type === "AssignmentExpression" && node.operator === "=" && node.left && node.left.type === "Identifier") put(node.left.name, node.right);
      if (node.type === "ReturnStatement" && node.argument) returns.push(node.argument);
    });
    const takesParam = (expr, seen = new Set()) => {
      if (!expr) return false;
      while (expr.type === "TSAsExpression" || expr.type === "TSNonNullExpression") expr = expr.expression;
      if (expr.type === "Identifier") return paramNames.has(expr.name) || (locals.has(expr.name) && !seen.has(expr.name) && takesParam(locals.get(expr.name), new Set([...seen, expr.name])));
      if (isCall(expr)) return expr.arguments.some(arg => takesParam(arg, seen));
      if (expr.type === "BinaryExpression") return takesParam(expr.left, seen) || takesParam(expr.right, seen);
      if (expr.type === "TemplateLiteral") return expr.expressions.some(e => takesParam(e, seen));
      return false;
    };
    const answerReturned = call => {
      if (!returns.length) return true; // the method gives nothing back: a plain hand-over
      if (returns.some(arg => arg === call)) return true;
      return returns.some(arg => arg.type === "Identifier" && held.get(arg.name) === call);
    };
    let handLine = null, handField = null;
    signs.ownWalk(entry.node, node => {
      if (handLine !== null || !isCall(node) || !isMember(node.callee) || node.callee.computed) return;
      let field = signs.thisFieldName(node.callee.object);
      if (!field && node.callee.object.type === "Identifier" && aliases.has(node.callee.object.name)) field = aliases.get(node.callee.object.name);
      if (!field) return;
      const chained = isMember(node.parent) && node.parent.parent && isCall(node.parent.parent) && node.parent.parent.callee === node.parent;
      if (chained) return;
      if (params.size && !node.arguments.some(arg => takesParam(arg))) return;
      if (answerReturned(node)) { handLine = lineOf(node); handField = field; }
    });
    return { handLine, handField, params: paramNames };
  }

  /** The classes of the language itself, and error shapes: plain data, not a foreign object. */
  excludedType(type) {
    const short = type.split(".").pop();
    return ["Array", "Map", "Set", "WeakMap", "WeakSet", "Date", "RegExp", "Promise", "Error", "Buffer", "URL", "URLSearchParams",
        "TextEncoder", "TextDecoder", "Blob", "File", "FormData", "Headers", "Request", "Response", "AbortController", "AbortSignal",
        "ReadableStream", "WritableStream", "TransformStream", "Event", "EventTarget", "CustomEvent", "MessageEvent", "EventEmitter",
        "Iterator", "Generator", "AsyncIterator"].includes(short) || /Error$/.test(short) || /Exception$/.test(short);
  }
  /** The contract methods of a type: all of an interface, the abstract ones of an abstract class, including parents. */
  contractOf(signs, full) {
    const out = new Set();
    const seen = new Set();
    const queue = [full];
    while (queue.length) {
      const one = queue.pop();
      if (seen.has(one)) continue;
      seen.add(one);
      const kind = signs.contractKind(one);
      if (kind === "interface") for (const name of signs.methodsOfType(one)) out.add(name);
      else if (kind === "abstract" || kind === "class") {
        const abstract = signs.ownAbstractMethods(one);
        if (abstract.size) for (const name of abstract) out.add(name);
        else if (kind === "abstract") for (const name of signs.methodsOfType(one)) out.add(name);
      }
      for (const parent of signs.heritage(one)) if (!seen.has(parent)) queue.push(parent);
    }
    return out;
  }
}

module.exports = AdapterSign;
