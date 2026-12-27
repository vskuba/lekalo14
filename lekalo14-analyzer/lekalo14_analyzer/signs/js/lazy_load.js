"use strict";
// Lazy Load: a method looks whether its own field is empty, makes the value, keeps
// it in the field and gives it back; with the field full it gives the same field back.
const { lineOf, isCall, isMember, walk, keyName } = require("../../js/signs_js.js");

class LazyLoadSign {
  constructor() {
    this.found = new Map(); // owner + field => {file, line}
  }

  read(signs, file) {
    for (const info of signs.classes.values()) {
      if (info.file !== file) continue;
      for (const entry of info.methods.values()) {
        if (entry.static || !entry.node || !entry.node.body || entry.node.body.type !== "BlockStatement") continue;
        const params = signs.methodParams(entry.node, file);
        if ([...params.values()].some(p => !p.hasDefault)) continue; // no required parameters
        if (signs.plainReturnType(entry, file)) continue;
        const paramNames = new Set(params.keys());
        const found = this.lazyIn(signs, info, entry, paramNames, file);
        if (found) this.found.set(info.full + "::" + found.field, { file, line: found.line });
      }
    }
  }

  join(signs) {
    for (const [key, fact] of this.found) {
      const owner = key.split("::")[0];
      const ownerRecord = signs.byName.get(owner);
      if (ownerRecord) signs.addGroup(ownerRecord, "lazy_load", owner, fact.file, fact.line, [owner]);
    }
  }

  /** {field, line} for a lazy method, or null. */
  lazyIn(signs, info, entry, paramNames, file) {
    this._signs = signs;
    const body = entry.node.body;
    // shape 1: return this.field ??= make() / ||= make(), or the assignment then a return of the field
    let assigns = [];
    signs.ownWalk(entry.node, node => {
      if (node.type === "AssignmentExpression" && (node.operator === "??=" || node.operator === "||=")) {
        const field = signs.thisFieldName(node.left);
        if (field && this.makesObject(node.right)) assigns.push({ field, line: lineOf(node), node });
      }
    });
    const returnsField = field => [...signs.ownStatements(entry)].some(ret => ret.argument && this.returnIsField(signs, ret.argument, field));
    for (const one of assigns) {
      if (this.keyedByCaller(entry, paramNames, one.field)) continue;
      const returnedDirectly = [...signs.ownStatements(entry)].some(ret => ret.argument === one.node);
      if (returnedDirectly || returnsField(one.field)) return { field: one.field, line: one.line };
    }
    // shape 2: if the field is empty, assign it; then return the field
    for (const statement of body.body) {
      if (statement.type !== "IfStatement") continue;
      const field = this.emptyField(signs, statement.test, paramNames);
      if (!field) continue;
      let assignLine = null;
      const scan = node => {
        if (assignLine !== null) return;
        if (node.type === "AssignmentExpression" && node.operator === "=" && signs.thisFieldName(node.left) === field &&
            this.makesObject(node.right)) assignLine = lineOf(node);
      };
      if (statement.consequent) {
        if (statement.consequent.type === "BlockStatement") walk(statement.consequent, scan);
        else scan(statement.consequent);
      }
      if (assignLine === null) continue;
      if (this.keyedByCaller(entry, paramNames, field)) continue;
      if (returnsField(field)) return { field, line: assignLine };
    }
    // shape 3: if the field is full, give it back; otherwise fill it and give it back
    for (const statement of body.body) {
      if (statement.type !== "IfStatement") continue;
      const field = this.fullField(signs, statement.test);
      if (!field) continue;
      const givesBack = (node, inBlock) => {
        if (!node) return false;
        if (node.type === "ReturnStatement") return this.returnIsField(signs, node.argument, field);
        if (node.type === "BlockStatement") return node.body.some(s => s.type === "ReturnStatement" && this.returnIsField(signs, s.argument, field));
        return false;
      };
      if (!givesBack(statement.consequent)) continue;
      let assignLine = null;
      signs.ownWalk(entry.node, node => {
        if (assignLine === null && node.type === "AssignmentExpression" && node.operator === "=" &&
            signs.thisFieldName(node.left) === field && this.makesObject(node.right) && lineOf(node) > lineOf(statement)) assignLine = lineOf(node);
      });
      if (assignLine !== null && this.keyedByCaller(entry, paramNames, field) === false && returnsField(field))
        return { field, line: assignLine };
    }
    return null;
  }

  /** Whether an expression is the plain field itself. */
  returnIsField(signs, expr, field) {
    while (expr && (expr.type === "TSAsExpression" || expr.type === "TSNonNullExpression")) expr = expr.expression;
    return signs.thisFieldName(expr) === field;
  }

  /** The field an empty check looks at, or null. */
  emptyField(signs, test, paramNames) {
    if (!test) return null;
    if (test.type === "UnaryExpression" && test.operator === "!") {
      const field = signs.thisFieldName(test.argument);
      return field && !this.usesParam(test.argument, paramNames) ? field : null;
    }
    if (test.type === "BinaryExpression" && (test.operator === "==" || test.operator === "===" || test.operator === "!=" || test.operator === "!==")) {
      const left = signs.thisFieldName(test.left), right = signs.thisFieldName(test.right);
      const nullSide = node => ["NullLiteral", "UndefinedLiteral"].includes(node.type) || (node.type === "Identifier" && node.name === "undefined");
      if (left && nullSide(test.right)) return left;
      if (right && nullSide(test.left)) return right;
      if (test.operator === "!=" || test.operator === "!==") return null;
      return null;
    }
    if (test.type === "CallExpression" && isMember(test.callee) && !test.callee.computed && keyName(test.callee.property) === "has") {
      const field = signs.thisFieldName(test.callee.object);
      if (field && test.arguments.length && !this.usesParam(test.arguments[0], paramNames)) return field;
    }
    return null;
  }

  /** The field a full check looks at: a truthy field or a field not null. */
  fullField(signs, test) {
    if (!test) return null;
    const field = signs.thisFieldName(test);
    if (field) return field;
    if (test.type === "BinaryExpression" && (test.operator === "!=" || test.operator === "!==")) {
      const left = signs.thisFieldName(test.left), right = signs.thisFieldName(test.right);
      const nullSide = node => ["NullLiteral", "UndefinedLiteral"].includes(node.type) || (node.type === "Identifier" && node.name === "undefined");
      if (left && nullSide(test.right)) return left;
      if (right && nullSide(test.left)) return right;
    }
    return null;
  }

  usesParam(expr, paramNames) {
    let found = false;
    walk(expr, node => { if (node.type === "Identifier" && paramNames.has(node.name)) found = true; });
    return found;
  }

  /** Whether the field is made from a new object or a call, not from a predicate. */
  makesObject(expr) {
    if (!expr) return false;
    if (expr.type === "NewExpression") return true;
    if (isCall(expr)) {
      const name = isMember(expr.callee) ? keyName(expr.callee.property) : expr.callee.type === "Identifier" ? expr.callee.name : null;
      return !name || !/^(is|has|can|should)[A-Z]/.test(name);
    }
    return false;
  }

  /** Whether the field is taken out under a key from the caller. */
  keyedByCaller(entry, paramNames, field) {
    if (!paramNames.size) return false;
    let found = false;
    this._signs.ownWalk(entry.node, node => {
      if (found) return;
      if (isMember(node) && node.computed && this._signs.thisFieldName(node.object) !== null && this.usesParam(node.property, paramNames)) found = true;
      if (isCall(node) && isMember(node.callee) && !node.callee.computed && keyName(node.callee.property) === "get" &&
          this._signs.thisFieldName(node.callee.object) !== null && node.arguments.length &&
          this.usesParam(node.arguments[0], paramNames)) found = true;
    });
    return found;
  }
}

module.exports = LazyLoadSign;
