"use strict";
// Registry: a class keeps objects or functions in a map; one method puts a parameter under
// another parameter key, another method gives the kept one back by its parameter key.
const { lineOf, isCall, isMember, walk, keyName, propName } = require("../../js/signs_js.js");

class RegistrySign {
  constructor() {
    this.found = new Map(); // owner => {file, line, proofs}
    this.shapes = new Map(); // full name => {methods, props}
  }

  read(signs, file) {
    for (const info of signs.classes.values()) {
      if (info.file !== file) continue;
      this.shapes.set(info.full, { methods: info.methods.size, props: info.fields.size });
      const maps = new Map(); // field => mapFieldInfo
      for (const field of this.fieldNames(signs, info)) {
        const mapInfo = this.mapFieldInfo(signs, info, field);
        if (mapInfo) maps.set(field, mapInfo);
      }
      if (!maps.size) continue;
      const methods = [...info.methods.values()].filter(entry => !entry.static && entry.node && !entry.noBody && entry.node.body);
      const writers = new Map(); // field => Set of method names
      const calls = new Map(); // method => Set of this-called method names
      for (const entry of methods) {
        const set = new Set();
        signs.ownWalk(entry.node, node => {
          if (isCall(node) && isMember(node.callee) && !node.callee.computed && node.callee.object.type === "ThisExpression") {
            const name = keyName(node.callee.property);
            if (name) set.add(name);
          }
          const field = this.writeField(signs, node, maps);
          if (field) {
            if (!writers.has(field)) writers.set(field, new Set());
            writers.get(field).add(entry.name);
          }
        });
        calls.set(entry.name, set);
      }
      const puts = new Map(); // field => Set of method names
      const proofs = new Map(); // field => Set of proof type names
      for (const entry of methods) {
        const params = signs.methodParams(entry.node, file);
        const locals = this.locals(entry.node);
        const record = (field, key, value) => {
          const valueName = value && value.type === "Identifier" ? value.name : null;
          if (valueName && !params.has(valueName) && !(value.type === "NewExpression" || isCall(value))) return;
          if (!valueName && !(value.type === "NewExpression" || isCall(value))) return;
          if (!this.keyIsName(key, valueName, params, locals, new Set())) return;
          const mapInfo = maps.get(field);
          if (mapInfo && mapInfo.key && !signs.isPlainName(mapInfo.key)) return; // an object key, not a name
          const proof = this.proof(signs, entry, value, valueName, params, maps.get(field), file);
          if (!proof) return;
          if (!puts.has(field)) puts.set(field, new Set());
          puts.get(field).add(entry.name);
          if (!proofs.has(field)) proofs.set(field, new Set());
          proofs.get(field).add(proof);
        };
        signs.ownWalk(entry.node, node => {
          if (node.type === "AssignmentExpression" && node.operator === "=" && isMember(node.left) && node.left.computed) {
            const field = this.aliasField(signs, node.left.object, locals);
            if (field && maps.has(field)) record(field, node.left.property, node.right);
          }
          if (isCall(node) && isMember(node.callee) && !node.callee.computed && keyName(node.callee.property) === "set" && node.arguments.length >= 2) {
            const field = this.aliasField(signs, node.callee.object, locals);
            if (field && maps.has(field)) record(field, node.arguments[0], node.arguments[1]);
          }
        });
      }
      if (!puts.size) continue;
      for (const entry of methods) {
        const params = signs.methodParams(entry.node, file);
        const locals = this.locals(entry.node);
        let done = false;
        signs.ownWalk(entry.node, node => {
          if (done || node.type !== "ReturnStatement" || !node.argument) return;
          for (const field of maps.keys()) {
            if (!puts.has(field) || (writers.get(field) || new Set()).has(entry.name)) continue;
            const keyName2 = this.getterKey(signs, node.argument, field, params, locals);
            if (!keyName2) continue;
            if (![...puts.get(field)].some(name => name !== entry.name)) continue;
            if (this.reachesWriter(entry.name, writers.get(field) || new Set(), calls)) continue;
            this.found.set(info.full, { file, line: lineOf(node), proofs: [...(proofs.get(field) || [])] });
            done = true;
            return;
          }
        });
        if (done) break;
      }
    }
  }

  join(signs) {
    for (const [owner, fact] of this.found) {
      if (!this.realProof(signs, fact.proofs, fact.file)) continue;
      const ownerRecord = signs.byName.get(owner);
      if (!ownerRecord) continue;
      signs.addGroup(ownerRecord, "registry", owner, fact.file, fact.line, [owner]);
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

  /** The map field an assignment or a .set writes, or null. */
  writeField(signs, node, maps) {
    if (node.type === "AssignmentExpression" && isMember(node.left)) {
      const field = signs.thisFieldName(node.left);
      if (field && maps.has(field)) return field;
    }
    if (isCall(node) && isMember(node.callee) && !node.callee.computed && keyName(node.callee.property) === "set") {
      const field = signs.thisFieldName(node.callee.object);
      if (field && maps.has(field)) return field;
    }
    return null;
  }

  /** Local names and what they were made from, in a method's own body. */
  locals(fn) {
    const out = new Map();
    const put = (name, init) => { if (name && init && !out.has(name)) out.set(name, init); };
    walk(fn.body, node => {
      if (node.type === "VariableDeclarator" && node.id && node.id.type === "Identifier" && node.init) put(node.id.name, node.init);
      if (node.type === "AssignmentExpression" && node.operator === "=" && node.left && node.left.type === "Identifier") put(node.left.name, node.right);
    });
    return out;
  }

  /** A key is a name: a string or untyped parameter, or something read from the kept thing. */
  keyIsName(expr, valueName, params, locals, seen) {
    while (expr && (expr.type === "TSAsExpression" || expr.type === "TSNonNullExpression" || expr.type === "TSSatisfiesExpression")) expr = expr.expression;
    if (!expr) return false;
    if (expr.type === "Identifier") {
      if (params.has(expr.name)) {
        const annotation = params.get(expr.name).annotation;
        // a string, an untyped or an any parameter is a name, not a number or a class
        return annotation === null || annotation === "TSStringKeyword";
      }
      if (locals.has(expr.name) && !seen.has(expr.name)) {
        seen.add(expr.name);
        return this.keyIsName(locals.get(expr.name), valueName, params, locals, seen);
      }
      return false;
    }
    if (isMember(expr) && !expr.computed) {
      return expr.object && expr.object.type === "Identifier" && expr.object.name === valueName;
    }
    if (isCall(expr)) {
      if (isMember(expr.callee) && !expr.callee.computed && expr.callee.object && expr.callee.object.type === "Identifier" && expr.callee.object.name === valueName) return true;
      return expr.arguments.length === 1 && this.keyIsName(expr.arguments[0], valueName, params, locals, seen);
    }
    if (expr.type === "BinaryExpression") return this.keyIsName(expr.left, valueName, params, locals, seen) ||
      this.keyIsName(expr.right, valueName, params, locals, seen);
    if (expr.type === "TemplateLiteral") return expr.expressions.length === 1 &&
      this.keyIsName(expr.expressions[0], valueName, params, locals, seen);
    return false;
  }

  /** The type that proves the kept thing is an object or a function, or null. */
  proof(signs, entry, value, valueName, params, mapInfo, file) {
    if (valueName && params.has(valueName)) {
      const type = params.get(valueName).type;
      if (type.func) return "callable";
      if (type.name) {
        const alias = signs.declOf(type.name);
        if (alias && alias.decl.kind === "type" && alias.decl.node.typeAnnotation && alias.decl.node.typeAnnotation.type === "TSFunctionType") return "callable";
      }
      if (type.name && this.isObjectName(signs, type.name)) return type.name;
      if (this.touchesValue(entry, valueName) || this.instanceofType(signs, entry, valueName, file)) {
        return this.instanceofType(signs, entry, valueName, file) ||
          (mapInfo && mapInfo.element && this.isObjectName(signs, mapInfo.element) ? mapInfo.element : null) ||
          (params.get(valueName).annotation === "TSAnyKeyword" || params.get(valueName).annotation === null ? "any-object" : null);
      }
    } else if (value && value.type === "NewExpression") {
      return signs.newType(value, file);
    }
    return mapInfo && mapInfo.element && this.isObjectName(signs, mapInfo.element) ? mapInfo.element : null;
  }

  touchesValue(entry, valueName) {
    let found = false;
    walk(entry.node.body, node => {
      if (!found && isMember(node) && node.object && node.object.type === "Identifier" && node.object.name === valueName) found = true;
    });
    return found;
  }

  instanceofType(signs, entry, valueName, file) {
    let found = null;
    walk(entry.node.body, node => {
      if (!found && node.type === "BinaryExpression" && node.operator === "instanceof" &&
          node.left && node.left.type === "Identifier" && node.left.name === valueName)
        found = signs.resolveName(node.right, file);
    });
    return found;
  }

  /** The map field an expression names, directly or through a local alias of this.field. */
  aliasField(signs, expr, locals) {
    if (!expr) return null;
    const direct = signs.thisFieldName(expr);
    if (direct) return direct;
    if (expr.type === "Identifier" && locals && locals.has(expr.name)) {
      const init = locals.get(expr.name);
      return init && init.type === "MemberExpression" && !init.computed ? signs.thisFieldName(init) : null;
    }
    return null;
  }

  /** The parameter key a getter gives back by, or null. */
  getterKey(signs, expr, field, params, locals) {
    while (expr && (expr.type === "TSAsExpression" || expr.type === "TSNonNullExpression")) expr = expr.expression;
    if (expr && expr.type === "LogicalExpression" && (expr.operator === "??" || expr.operator === "||") &&
        (expr.right.type === "NullLiteral" || (expr.right.type === "Identifier" && expr.right.name === "undefined")))
      expr = expr.left;
    if (isCall(expr) && isMember(expr.callee) && !expr.callee.computed && keyName(expr.callee.property) === "get" &&
        this.aliasField(signs, expr.callee.object, locals) === field && expr.arguments.length === 1 &&
        expr.arguments[0].type === "Identifier" && params.has(expr.arguments[0].name))
      return expr.arguments[0].name;
    if (isMember(expr) && expr.computed && this.aliasField(signs, expr.object, locals) === field &&
        expr.property.type === "Identifier" && params.has(expr.property.name))
      return expr.property.name;
    return null;
  }

  /** Whether the getter itself can reach a method that writes the map. */
  reachesWriter(method, writers, calls) {
    const queue = [method], seen = new Set([method]);
    while (queue.length) {
      for (const called of calls.get(queue.pop()) || new Set()) {
        if (writers.has(called)) return true;
        if (!seen.has(called)) { seen.add(called); queue.push(called); }
      }
    }
    return false;
  }

  /** A proof is a class of this project, an imported class or a function type, not a template name. */
  realProof(signs, proofs, file) {
    for (const type of proofs) {
      if (type === "callable" || type === "any-object") return true;
      const alias = signs.declOf(type);
      if (alias && alias.decl.kind === "type" && alias.decl.node.typeAnnotation && alias.decl.node.typeAnnotation.type === "TSTypeLiteral") return true;
      if (signs.isProjectType(type)) {
        if (signs.contractKind(type) === "interface") return true;
        const shape = this.shapes.get(type);
        if (shape) return shape.methods > 0 || shape.props === 0;
        const info = signs.classes.get(type);
        if (info) return info.methods.size > 0 || info.fields.size === 0;
        continue;
      }
      if (signs.importedType(file, type)) return true;
    }
    return false;
  }
  /** A map-like field: {kind: "map" | "object", element, key} or null for lists and plain fields. */
  mapFieldInfo(signs, info, field) {
    const declared = info.fields.get(field);
    if (declared && declared.type && declared.type.map) return { kind: "map", element: declared.type.element, key: declared.type.key ?? null };
    const type = signs.fieldTypeInfo(info, field);
    if (type && type.map) return { kind: "map", element: type.element, key: type.key ?? null };
    if (type && type.list) return null;
    const initIsMap = node => node && node.type === "NewExpression" && node.callee.type === "Identifier" && node.callee.name === "Map";
    const initIsObject = node => node && (node.type === "ObjectExpression" ||
        (isCall(node) && isMember(node.callee) && !node.callee.computed && keyName(node.callee.property) === "create" &&
         node.callee.object && node.callee.object.type === "Identifier" && node.callee.object.name === "Object" &&
         node.arguments.length === 1 && node.arguments[0].type === "NullLiteral"));
    if (declared && declared.value) {
      if (initIsMap(declared.value)) return { kind: "map", element: null, key: null };
      if (initIsObject(declared.value)) return { kind: "object", element: null, key: null };
    }
    const scan = node => {
      let found = null;
      walk(node, n => {
        if (found) return;
        if (n.type === "AssignmentExpression" && n.operator === "=" && signs.thisFieldName(n.left) === field) {
          if (initIsMap(n.right)) found = { kind: "map", element: null, key: null };
          else if (initIsObject(n.right)) found = { kind: "object", element: null, key: null };
        }
      });
      return found;
    };
    if (info.ctor && info.ctor.body) {
      const found = scan(info.ctor.body);
      if (found) return found;
    }
    for (const entry of info.methods.values()) {
      if (!entry.node || entry.noBody || !entry.node.body) continue;
      const found = scan(entry.node.body);
      if (found) return found;
    }
    return null;
  }

  /** Whether a type name can hold an object or a function, not plain data. */
  isObjectName(signs, name) {
    return !!name && !signs.isPlainName(name);
  }
}

module.exports = RegistrySign;
