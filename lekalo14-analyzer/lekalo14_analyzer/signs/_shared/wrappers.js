"use strict";
// Shared by Decorator, Proxy, Chain of Responsibility, Composite and Visitor:
// wrapper rows and the group shape they share.
const { lineOf, isCall, isMember, walk, keyName, propName } = require("../../js/signs_js.js");

function isKept(node) {
  if (!node) return false;
  if (node.type === "TSNonNullExpression" || node.type === "TSAsExpression") return isKept(node.expression);
  if (isMember(node) && node.computed) return isKept(node.object);
  if (isCall(node) && isMember(node.callee) && !node.callee.computed && keyName(node.callee.property) === "get") return isKept(node.callee.object);
  return isMember(node) && !node.computed && node.object.type === "ThisExpression";
}

function mentionsHeld(node, field, info) {
  let found = false;
  walk(node, n => {
    if (found) return false;
    if (isMember(n) && n.object.type === "ThisExpression" && !n.computed && propName(n.property) === field) found = true;
  });
  return found;
}

function aboutHeld(condition, field, info) {
  if (!mentionsHeld(condition, field, info)) return false;
  let nullish = false;
  walk(condition, n => {
    if (n.type === "NullLiteral" || (n.type === "Identifier" && n.name === "undefined")) nullish = true;
    if (n.type === "UnaryExpression" && n.operator === "!") nullish = true;
    if (n.type === "BinaryExpression" && /^(==|===|!=|!==)$/.test(n.operator)) nullish = true;
    if (n.type === "OptionalMemberExpression" || n.type === "OptionalCallExpression") nullish = true;
  });
  return nullish;
}

function lastStatement(step) {
  if (!step) return null;
  if (step.type === "BlockStatement") return step.body[step.body.length - 1] || null;
  if (step.type === "IfStatement") return lastStatement(step.consequent);
  if (step.type === "ExpressionStatement" && step.expression && step.expression.type === "IfStatement") return lastStatement(step.expression);
  return step;
}

function constant(node) {
  if (!node) return true;
  if (["StringLiteral", "NumericLiteral", "BooleanLiteral", "NullLiteral", "BigIntLiteral", "RegExpLiteral"].includes(node.type)) return true;
  if (node.type === "Identifier" && node.name === "undefined") return true;
  if (node.type === "TemplateLiteral" && node.expressions.length === 0) return true;
  return false;
}

function refuses(step) {
  const last = lastStatement(step);
  if (!last) return false;
  if (last.type === "ThrowStatement") return true;
  if (last.type !== "ReturnStatement") return false;
  const value = last.argument;
  return !value || constant(value) || isKept(value);
}

/** What a method does with the call to the object it holds. */
function wayOf(body, call, field, info, method) {
  const callName = keyName(call.callee.property);
  const steps = body ? (body.type === "BlockStatement" ? body.body : [body]) : [];
  const holds = node => {
    let found = false;
    if (!node) return false;
    walk(node, n => {
      if (found) return false;
      if (n === call) found = true;
    });
    return found;
  };
  const passes = nodes => {
    let found = false;
    for (const node of nodes) {
      if (!node) continue;
      walk(node, n => {
        if (found) return false;
        if (isCall(n) && isMember(n.callee) && keyName(n.callee.property) === callName) found = true;
      });
    }
    return found;
  };
  const optional = () => (info.set.has(field) ? "chain_of_responsibility" : "decorator");
  // return this.kept[x] ??= this.inner.send(x), or the same as a logical expression
  let coalesced = null;
  walk(body, n => {
    if (coalesced) return false;
    if (n.type === "AssignmentExpression" && (n.operator === "??=" || n.operator === "||=") && isKept(n.left) && holds(n.right))
      coalesced = "proxy";
    if (n.type === "LogicalExpression" && (n.operator === "??" || n.operator === "||")) {
      const left = n.left;
      if (isKept(left) && holds(n.right)) coalesced = "proxy";
      if (left.type === "AssignmentExpression" && (left.operator === "??=" || left.operator === "||=") && isKept(left.left) && holds(left.right))
        coalesced = "proxy";
      if (n.right.type === "AssignmentExpression" && (n.right.operator === "??=" || n.right.operator === "||=") &&
          isKept(n.right.left) && holds(n.right.right)) coalesced = "proxy";
    }
    if (n.type === "ConditionalExpression" && isKept(n.consequent) && holds(n.alternate)) coalesced = "proxy";
    if (n.type === "ConditionalExpression" && isKept(n.alternate) && holds(n.consequent)) coalesced = "proxy";
  });
  if (coalesced) return coalesced;
  for (let i = 0; i < steps.length; i++) {
    const step = steps[i];
    if (step.type === "IfStatement") {
      const condition = step.test;
      const then = step.consequent;
      const other = step.alternate;
      if (holds(then) || holds(other)) {
        const here = holds(then) ? then : other;
        const rest = holds(then) ? (other ? [other] : steps.slice(i + 1)) : [then];
        if (aboutHeld(condition, field, info) && !assignsField(here, field, info)) return optional();
        let keeps = false;
        walk(here, n => {
          if (n.type === "AssignmentExpression" && isKept(n.left) && holds(n.right)) keeps = true;
        });
        if (keeps) return "proxy";
        if (passes(rest)) return "decorator";
        const asked = condition;
        const tried = asked.type === "UnaryExpression" && asked.operator === "!" &&
          isCall(asked.argument) && isMember(asked.argument.callee) && asked.argument.callee.object.type === "ThisExpression";
        const alone = steps.length === 1 && !other && !tried;
        if (alone) return "proxy";
        return "chain_of_responsibility";
      }
      if (aboutHeld(condition, field, info) && !assignsField(then, field, info)) return optional();
      const last = lastStatement(step);
      if (last && last.type === "ThrowStatement") return "proxy";
      if (last && last.type === "ReturnStatement") {
        const value = last.argument;
        return !value || constant(value) || isKept(value) ? "proxy" : "chain_of_responsibility";
      }
      continue;
    }
    if (holds(step)) {
      const expr = step.type === "ReturnStatement" ? step.argument : step.type === "ExpressionStatement" ? step.expression : null;
      if (expr && expr.type === "ConditionalExpression") {
        const a = holds(expr.consequent);
        const b = holds(expr.alternate);
        if (a && b) return "decorator";
        if ((a && isKept(expr.alternate)) || (b && isKept(expr.consequent)) ||
            (a && constant(expr.alternate)) || (b && constant(expr.consequent))) return "proxy";
        if (a || b) return "chain_of_responsibility";
      }
      return "decorator";
    }
  }
  return "decorator";
}

function assignsField(node, field, info) {
  let found = false;
  walk(node, n => {
    if (found) return false;
    if (n.type === "AssignmentExpression" && isMember(n.left) && n.left.object.type === "ThisExpression" &&
        !n.left.computed && propName(n.left.property) === field) found = true;
  });
  return found;
}

function asksNext(body, field, info) {
  let found = false;
  walk(body, n => {
    if (found) return false;
    if ((n.type === "BinaryExpression" && /^(==|===|!=|!==)$/.test(n.operator) &&
         (n.left.type === "NullLiteral" || n.right.type === "NullLiteral" ||
          (n.left.type === "Identifier" && n.left.name === "undefined") || (n.right.type === "Identifier" && n.right.name === "undefined")) &&
         mentionsHeld(n, field, info)) ||
        n.type === "OptionalMemberExpression" && mentionsHeld(n, field, info)) found = true;
  });
  return found;
}

/** Wrapper rows of one file, classified as decorator, proxy or chain of responsibility. */
function wrapperRows(signs, file) {
  const rows = [];
  for (const info of signs.classes.values()) {
    if (info.file !== file) continue;
    for (const method of info.methods.values()) {
      if (method.static || !method.node || method.noBody) continue;
      const body = method.node.body;
      if (!body) continue;
      const seen = new Set();
      walk(body, call => {
        if (!isCall(call)) return;
        if (!isMember(call.callee) || call.callee.computed) return;
        if (keyName(call.callee.property) !== method.name) return;
        const target = call.callee.object;
        if (!isMember(target) || target.computed || target.object.type !== "ThisExpression") return;
        const field = propName(target.property);
        if (!field) return;
        const how = info.late.has(field) ? "late" : info.set.has(field) ? "set" : info.given.has(field) ? "given" : null;
        if (!how) return;
        const key = field + ":" + lineOf(call);
        if (seen.has(key)) return;
        seen.add(key);
        const entry = info.late.get(field) || info.set.get(field) || info.given.get(field);
        const declared = info.fields.get(field);
        const typeName = (entry && entry.type && entry.type.name) || (declared && declared.type && declared.type.name) || null;
        let matched = null;
        const opaque = (entry && entry.type && entry.type.any) || (declared && declared.type && declared.type.any);
        if (typeName) matched = signs.matchType(info, typeName, method.name);
        else if (!opaque) {
          const inferred = signs.inferOwnInterface(info, method.name);
          if (inferred) matched = { of_type: inferred, exact: true };
          else if (info.set.has(field) || info.given.has(field)) {
            const heirs = signs.below(info.full).filter(heir => signs.hasMethodInTree(heir, method.name));
            if (heirs.length >= 2) matched = { of_type: info.full, exact: true };
          }
        }
        if (!matched) return;
        let kind = how === "late" ? "proxy" : wayOf(body, call, field, info, method);
        if (how === "set" && kind === "decorator" && asksNext(body, field, info)) kind = "chain_of_responsibility";
        rows.push({ kind, class: info.full, of_type: matched.of_type, file: info.file, line: lineOf(call), same: [method.name] });
      });
      // the next link comes with the call: handle(x, next) { return next.handle(x); }
      const params = new Map();
      for (const raw of method.node.params || []) {
        let p = raw;
        if (p.type === "AssignmentPattern") p = p.left;
        if (p.type === "TSParameterProperty") p = p.parameter;
        if (p.type === "Identifier") params.set(p.name, { node: p, type: signs.typeOf(p.typeAnnotation, info.file).name });
      }
      if (params.size > 1) {
        walk(body, call => {
          if (!isCall(call)) return;
          let param = null;
          if (isMember(call.callee) && !call.callee.computed && call.callee.object.type === "Identifier") {
            const p = params.get(call.callee.object.name);
            if (p && keyName(call.callee.property) === method.name) {
              const byName = call.callee.object.name.toLowerCase().startsWith("next");
              const byType = p.type && (signs.above(info.full).includes(p.type) || p.type === info.full);
              if (byName || byType) param = p;
            }
          } else if (call.callee.type === "Identifier") {
            const p = params.get(call.callee.name);
            if (p && call.callee.name.toLowerCase().startsWith("next")) param = p;
          }
          if (!param) return;
          rows.push({ kind: "chain_of_responsibility", class: info.full, of_type: null, file: info.file, line: lineOf(call), same: [method.name] });
        });
      }
    }
  }
  return rows;
}

/** Prove the wrapper rows and write one group per kind and interface. */
function joinWrappers(signs, rows, onlyKind = null) {
  const groups = new Map();
  for (const row of rows) {
    const info = signs.classes.get(row.class);
    if (!info) continue;
    let kind = row.kind;
    let ofType = row.of_type;
    const above = signs.above(row.class);
    const same = new Set(row.same || []);
    if (ofType === row.class && kind === "composite") {
      if (!signs.below(row.class).length) continue;
    } else if (ofType === row.class) {
      const heirs = signs.below(row.class).filter(heir => [...same].some(m => signs.methodsOfType(heir).has(m)));
      if (heirs.length < 2) continue;
    } else if (ofType !== null && !above.includes(ofType)) {
      const both = kind !== "decorator"
        ? signs.above(ofType).filter(parent => above.includes(parent) && [...same].some(m => signs.methodsOfType(parent).has(m)))
        : [];
      if (!both.length) continue;
      kind = kind === "composite" ? kind : "proxy";
      ofType = both[0];
    }
    if (ofType && ofType !== row.class && same.size) {
      const can = signs.methodsOfType(ofType);
      const shared = [...same].filter(m => can.has(m)).length;
      if (2 * shared < can.size) continue;
    }
    if (ofType === null && (kind === "visitor" || kind === "chain_of_responsibility")) {
      const shared = above.filter(parent => [...same].some(m => signs.methodsOfType(parent).has(m)));
      if (!shared.length && kind !== "visitor") continue;
      ofType = shared.length ? shared[shared.length - 1] : row.class;
    }
    const key = kind + "\u0000" + (ofType || row.class);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push({ ...row, kind, of_type: ofType });
  }
  for (const all of groups.values()) {
    const first = all[0];
    const parts = new Set(all.map(one => one.class));
    if (first.kind === "decorator" || first.kind === "chain_of_responsibility") {
      for (const one of all) for (const heir of signs.below(one.class)) parts.add(heir);
    }
    if (onlyKind && first.kind !== onlyKind) continue;
    const owner = signs.byName.get(first.class);
    signs.addGroup(owner, first.kind, first.of_type, first.file, first.line, [...parts]);
  }
}

module.exports = { wrapperRows, joinWrappers };
