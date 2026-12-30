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
        if (this.plainReturnType(entry, file)) continue;
        if (this.plainReturn(entry)) continue; // a boolean, text, number or collection reader gives plain data back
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
    const plainField = field => {
      const type = signs.fieldTypeInfo(info, field);
      return !!type && (type.list || type.map || (type.name && signs.isPlainName(type.name)));
    };
    // shape 1: return this.field ??= make() / ||= make(), or the assignment then a return of the field
    let assigns = [];
    signs.ownWalk(entry.node, node => {
      if (node.type === "AssignmentExpression" && (node.operator === "??=" || node.operator === "||=")) {
        const field = signs.thisFieldName(node.left);
        if (field && !plainField(field) && this.makesObject(node.right)) assigns.push({ field, line: lineOf(node), node });
      }
    });
    const returnsField = field => [...this.ownStatements(signs, entry)].some(ret => ret.argument && this.returnIsField(signs, ret.argument, field));
    const allGiveField = field => {
      const rets = [...this.ownStatements(signs, entry)].filter(ret => ret.argument);
      return rets.length > 0 && rets.every(ret => this.returnIsField(signs, ret.argument, field));
    };
    for (const one of assigns) {
      if (this.keyedByCaller(entry, paramNames, one.field)) continue;
      const returnedDirectly = [...this.ownStatements(signs, entry)].some(ret => ret.argument === one.node);
      if (returnedDirectly || allGiveField(one.field)) return { field: one.field, line: one.line };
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
            this.makesObject(node.right) && !plainField(field)) assignLine = lineOf(node);
      };
      if (statement.consequent) {
        if (statement.consequent.type === "BlockStatement") walk(statement.consequent, scan);
        else scan(statement.consequent);
      }
      if (assignLine === null) continue;
      if (this.keyedByCaller(entry, paramNames, field)) continue;
      if (allGiveField(field)) return { field, line: assignLine };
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
            signs.thisFieldName(node.left) === field && this.makesObject(node.right) && !plainField(field) && lineOf(node) > lineOf(statement)) assignLine = lineOf(node);
      });
      if (assignLine !== null && this.keyedByCaller(entry, paramNames, field) === false && allGiveField(field))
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

  /** Whether the return type says plain data: a keyword, a collection or a built-in value. */
  plainReturn(entry) {
    const annotation = entry.node.returnType;
    if (!annotation) return false;
    const node = annotation.typeAnnotation;
    if (!node) return false;
    if (["TSStringKeyword", "TSNumberKeyword", "TSBooleanKeyword", "TSBigIntKeyword", "TSNullKeyword", "TSUndefinedKeyword", "TSVoidKeyword"].includes(node.type)) return true;
    if (node.type === "TSArrayType") return true;
    if (node.type === "TSTypeReference") {
      const name = (node.typeName.type === "Identifier" ? node.typeName.name : "").split(".").pop();
      return ["Array", "Map", "Set", "WeakMap", "WeakSet", "Promise", "Date", "RegExp", "Record"].includes(name);
    }
    return false;
  }

  /** Whether the field is made from a new working object or a call, not plain data or a collection. */
  makesObject(expr) {
    if (!expr) return false;
    if (expr.type === "NewExpression") {
      if (expr.callee.type !== "Identifier") return true;
      return !["Array", "Map", "Set", "WeakMap", "WeakSet", "Promise", "Date", "RegExp", "Error", "Object"].includes(expr.callee.name);
    }
    if (isCall(expr)) return true;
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
  /** Whether a method's declared answer is plain data: a primitive, a null, or an array of them. */
  plainReturnType(entry, file) {
    if (!entry || !entry.node || !entry.node.returnType) return false;
    const node = entry.node.returnType.type === "TSTypeAnnotation" ? entry.node.returnType.typeAnnotation : entry.node.returnType;
    if (!node) return false;
    const primitive = t => /^(TSStringKeyword|TSNumberKeyword|TSBooleanKeyword|TSBigIntKeyword|TSSymbolKeyword|TSNullKeyword|TSUndefinedKeyword|TSVoidKeyword)$/.test(t.type);
    if (primitive(node)) return true;
    if (node.type === "TSArrayType") return this.plainReturnType({ node: { returnType: { type: "TSTypeAnnotation", typeAnnotation: node.elementType } } }, file);
    if (node.type === "TSUnionType") return node.types.length > 0 && node.types.every(primitive);
    return false;
  }

  /** The statements of a method's own body, without nested functions. */
  ownStatements(signs, entry) {
    if (!entry || !entry.node || !entry.node.body || entry.node.body.type !== "BlockStatement") return [];
    const out = [];
    signs.ownWalk(entry.node, node => {
      if (node.type === "ReturnStatement") out.push(node);
    });
    return out;
  }
}

module.exports = LazyLoadSign;
