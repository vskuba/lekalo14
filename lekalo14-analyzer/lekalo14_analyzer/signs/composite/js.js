"use strict";
// Composite: a class loops over its children and calls its own method on each.
const { lineOf, isCall, isMember, isFunction, walk, keyName, propName } = require("../../js/signs_js.js");
const { joinWrappers } = require("../_shared/wrappers.js");

class CompositeSign {
  constructor() {
    this.rows = [];
  }

  read(signs, file) {
    for (const info of signs.classes.values()) {
      if (info.file !== file) continue;
      for (const method of info.methods.values()) {
        if (method.static || !method.node || method.noBody) continue;
        const body = method.node.body;
        if (!body) continue;
        const seen = new Set();
        const fieldOf = node => {
          if (!isMember(node) || node.computed || node.object.type !== "ThisExpression") return null;
          const name = propName(node.property);
          if (!name) return null;
          return info.fields.has(name) || info.given.has(name) || info.set.has(name) || info.late.has(name) || info.created.has(name) ? name : null;
        };
        const elementOf = field => {
          const entry = info.given.get(field) || info.set.get(field) || info.late.get(field);
          const declared = info.fields.get(field);
          const type = (declared && declared.type && (declared.type.list || declared.type.name) ? declared.type : null) ||
            (entry && entry.type && (entry.type.list || entry.type.name) ? entry.type : null);
          if (type && type.list && type.element) return type.element;
          if (type && type.name) return type.name;
          if (type && type.any) return null;
          return signs.inferOwnInterface(info, method.name);
        };
        const calls = (node, variable) => {
          let found = false;
          walk(node, n => {
            if (found) return false;
            if (isCall(n) && isMember(n.callee) && !n.callee.computed && keyName(n.callee.property) === method.name &&
                n.callee.object.type === "Identifier" && n.callee.object.name === variable) found = true;
          });
          return found;
        };
        const record = (place, field) => {
          const key = field + ":" + lineOf(place);
          if (seen.has(key)) return;
          seen.add(key);
          const element = elementOf(field);
          if (!element) return;
          const matched = signs.matchType(info, element, method.name);
          if (!matched) return;
          this.rows.push({ kind: "composite", class: info.full, of_type: matched.of_type, file: info.file, line: lineOf(place), same: [method.name] });
        };
        walk(body, node => {
          if (node.type === "ForOfStatement") {
            const field = fieldOf(node.right);
            if (!field) return;
            let variable = null;
            if (node.left.type === "VariableDeclaration" && node.left.declarations.length === 1) {
              const id = node.left.declarations[0].id;
              if (id.type === "Identifier") variable = id.name;
            } else if (node.left.type === "Identifier") variable = node.left.name;
            if (variable && calls(node.body, variable)) record(node, field);
          } else if (isCall(node) && isMember(node.callee) && !node.callee.computed &&
                     /^(forEach|map)$/.test(keyName(node.callee.property) || "") && node.arguments.length) {
            const field = fieldOf(node.callee.object);
            const fn = node.arguments[0];
            if (!field || !fn || !(isFunction(fn) || fn.type === "Identifier")) return;
            let variable = null;
            if (fn.type === "Identifier") variable = fn.name;
            else if (fn.params && fn.params[0] && fn.params[0].type === "Identifier") variable = fn.params[0].name;
            if (!variable) return;
            const inside = fn.type === "Identifier" ? null : fn.body;
            if (inside ? calls(inside, variable) : this.callsNamed(body, fn.name, method.name)) record(node, field);
          }
        });
      }
    }
  }

  join(signs) {
    joinWrappers(signs, this.rows);
  }

  callsNamed(body, functionName, methodName) {
    let found = false;
    walk(body, n => {
      if (found) return false;
      if (isCall(n) && isMember(n.callee) && keyName(n.callee.property) === functionName) found = true;
    });
    return found;
  }
}

module.exports = CompositeSign;
