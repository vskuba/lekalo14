"use strict";
// Template Method: a ready method of a parent calls a step only the children write,
// and two or more children write that step with work of their own.
const { lineOf, isCall, isMember, walk, keyName } = require("../../js/signs_js.js");

class TemplateMethodSign {
  constructor() {
    this.facts = new Map(); // full => {file, abstract, kinds, templates}
  }

  read(signs, file) {
    for (const info of signs.classes.values()) {
      if (info.file !== file) continue;
      const kinds = new Map();
      for (const entry of info.methods.values()) {
        if (!entry.static && entry.node && !entry.noBody && entry.node.body) kinds.set(entry.name, this.bodyKind(signs, info, entry, new Set()));
      }
      const abstract = signs.ownAbstractMethods(info.full);
      // In plain JavaScript a step may be declared nowhere in the parent: the parent
      // calls this.step, and only the children write it.
      const known = new Set(info.methods.keys());
      for (const ancestor of signs.above(info.full)) {
        const ancestorInfo = signs.classes.get(ancestor);
        if (ancestorInfo) for (const name of ancestorInfo.methods.keys()) known.add(name);
      }
      for (const child of signs.below(info.full)) {
        const childInfo = signs.classes.get(child);
        if (childInfo) for (const name of childInfo.methods.keys()) if (!known.has(name) && abstract.has(name)) known.add(name);
      }
      const templates = new Map(); // method => [{line, step}]
      for (const entry of info.methods.values()) {
        if (entry.static || signs.isAbstractEntry(entry) || !entry.node || !entry.node.body || !entry.node.body.body) continue;
        if (entry.node.body.body.length === 1 && entry.node.body.body[0].type === "ReturnStatement") continue; // only delegates
        const calls = [];
        signs.ownWalk(entry.node, node => {
          if (isCall(node) && isMember(node.callee) && !node.callee.computed && node.callee.object.type === "ThisExpression") {
            const step = keyName(node.callee.property);
            if (step && (abstract.has(step) || !known.has(step))) calls.push({ line: lineOf(node), step });
          }
        });
        if (calls.length) templates.set(entry.name, calls);
      }
      this.facts.set(info.full, { file, abstract, kinds, templates });
    }
  }

  join(signs) {
    for (const [parent, fact] of this.facts) {
      if (!fact.templates.size) continue;
      let best = null;
      for (const [method, calls] of fact.templates) {
        const steps = [...new Set(calls.map(call => call.step))];
        // per step: children that write it with work of their own
        const workSteps = new Map();
        const parts = new Set();
        for (const child of signs.below(parent)) {
          for (const step of steps) {
            const kind = this.implementationKind(signs, child, [step], parent);
            if (!kind || kind === "empty" || kind === "read") continue;
            parts.add(child);
            if (!workSteps.has(step)) workSteps.set(step, new Set());
            workSteps.get(step).add(child);
          }
        }
        const goodSteps = [...workSteps.entries()].filter(([, children]) => children.size >= 2);
        const allFactory = goodSteps.length > 0 && goodSteps.every(([step]) => [...workSteps.get(step)].every(c => this.facts.get(c)?.kinds.get(step) === "new"));
        const allLiteral = goodSteps.length > 0 && goodSteps.every(([step]) => [...workSteps.get(step)].every(c => this.facts.get(c)?.kinds.get(step) === "literal"));
        if (parts.size < 2 || !goodSteps.length || allFactory || allLiteral) continue;
        // two working steps, or one working step plus statements of the skeleton's own
        const parentInfo = signs.classes.get(parent);
        const skeleton = parentInfo?.methods.get(method)?.node;
        const ownStatements = skeleton?.body?.body?.some(s => !(s.type === "ExpressionStatement" && isCall(s.expression) && isMember(s.expression.callee) && !s.expression.callee.computed && s.expression.callee.object.type === "ThisExpression")) || false;
        if (goodSteps.length < 2 && !ownStatements) continue;
        if (!best || parts.size > best.parts.size ||
            (parts.size === best.parts.size && (calls.length > best.calls.length ||
             (calls.length === best.calls.length && calls[0].line < best.calls[0].line))))
          best = { method, calls, parts, nonEmpty: goodSteps.map(([step]) => step) };
      }
      if (!best) continue;
      const parts = best.parts;
      const ownerRecord = signs.byName.get(parent);
      if (!ownerRecord) continue;
      signs.addGroup(ownerRecord, "template_method", parent + "::" + best.method, fact.file, best.calls[0].line, [parent, ...parts]);
    }
  }

  /** The kind of a step as the child itself writes it, or null. An inherited step is the parent's work. */
  implementationKind(signs, child, steps, parent) {
    const info = signs.classes.get(child);
    if (!info) return null;
    for (const step of steps) {
      if (!info.methods.has(step)) continue;
      if (signs.isAbstractEntry(info.methods.get(step))) continue;
      return this.facts.get(child)?.kinds.get(step) || null;
    }
    return null;
  }

  /** "empty", "new", "literal", "read" or "other" for a method body. */
  bodyKind(signs, info, entry, seen) {
    if (!entry.node.body || entry.node.body.type !== "BlockStatement") return "other";
    if (!entry.node.body.body.length) return "empty";
    // a step that only reads a field is a computed property, not work
    if (entry.node.body.body.every(s => s.type === "ReturnStatement" && s.argument && this.readsOnlyField(s.argument))) return "read";
    let hasThrow = false, returns = [];
    const made = new Set();
    signs.ownWalk(entry.node, node => {
      if (node.type === "ThrowStatement") hasThrow = true;
      if (node.type === "ReturnStatement" && node.argument) returns.push(node.argument);
      if (node.type === "VariableDeclarator" && node.id && node.id.type === "Identifier" && node.init) {
        if (this.isNewValue(signs, info, node.init, made, seen)) made.add(node.id.name);
        else made.delete(node.id.name);
      }
      if (node.type === "AssignmentExpression" && node.operator === "=" && node.left && node.left.type === "Identifier") {
        if (this.isNewValue(signs, info, node.right, made, seen)) made.add(node.left.name);
        else made.delete(node.left.name);
      }
    });
    if (hasThrow) return "other";
    if (returns.length && returns.every(expr => this.isNewValue(signs, info, expr, made, seen))) return "new";
    if (returns.length === 1 && this.isLiteral(returns[0])) return "literal";
    return "other";
  }

  /** Whether an expression makes a new object, directly or through a made variable or a helper. */
  isNewValue(signs, info, expr, made, seen) {
    if (!expr) return false;
    while (expr.type === "TSAsExpression" || expr.type === "TSNonNullExpression") expr = expr.expression;
    if (expr.type === "NewExpression") return true;
    if (expr.type === "Identifier") return made.has(expr.name);
    if (isCall(expr) && isMember(expr.callee) && !expr.callee.computed) {
      if (expr.callee.object.type === "ThisExpression") {
        const key = keyName(expr.callee.property);
        const helper = info.methods.get(key);
        if (!helper || seen.has(key)) return false;
        return this.returnsNew(signs, info, helper, new Set([...seen, key]));
      }
      return expr.callee.object.type === "Identifier"; // a static factory call
    }
    return false;
  }

  returnsNew(signs, info, entry, seen) {
    if (!entry.node || !entry.node.body || entry.node.body.type !== "BlockStatement") return false;
    let found = false, bad = false;
    signs.ownWalk(entry.node, node => {
      if (node.type === "ReturnStatement") {
        if (!node.argument || !this.isNewValue(signs, info, node.argument, new Set(), seen)) bad = true;
      }
    });
    return !bad && !!entry.node.body.body.length;
  }

  /** Whether an expression only walks this.field, with no call in it. */
  readsOnlyField(expr) {
    let root = expr;
    while (isMember(root) && !root.computed) root = root.object;
    if (root.type !== "ThisExpression") return false;
    let foundCall = false;
    walk(expr, node => { if (node.type === "CallExpression") foundCall = true; });
    return !foundCall;
  }

  isLiteral(expr) {
    if (!expr) return false;
    if (["StringLiteral", "NumericLiteral", "BooleanLiteral", "NullLiteral", "BigIntLiteral", "RegExpLiteral"].includes(expr.type)) return true;
    if (expr.type === "TemplateLiteral") return expr.expressions.length === 0;
    if (expr.type === "ArrayExpression") return expr.elements.every(element => element === null || this.isLiteral(element));
    if (isMember(expr) && !expr.computed) return expr.object.type === "Identifier"; // a named constant
    return false;
  }
}

module.exports = TemplateMethodSign;
