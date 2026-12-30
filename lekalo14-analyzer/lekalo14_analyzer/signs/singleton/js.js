"use strict";
// Singleton: a class makes its one object in a static method, keeps it in a static
// field only when the field is empty, and returns that field.
const { lineOf, isMember, walk, propName } = require("../../js/signs_js.js");

class SingletonSign {
  constructor() {
    this.found = []; // {info, place}
  }

  read(signs, file) {
    for (const info of signs.classes.values()) {
      if (info.file !== file) continue;
      const made = [];
      walk(info.node, n => {
        if (n.type === "NewExpression" && this.createsClass(signs, n, info)) made.push(n);
      });
      if (made.length !== 1) continue;
      let place = null;
      for (const method of info.methods.values()) {
        if (!method.static || !method.node || method.noBody) continue;
        const body = method.node.body;
        if (!body) continue;
        const node = body.type === "BlockStatement" ? body : null;
        const steps = node ? node.body : [];
        let keeps = null;
        walk(body, n => {
          if (keeps) return;
          if (n.type === "AssignmentExpression") {
            const field = this.staticField(signs, n.left, info);
            if (!field) return;
            const right = n.right;
            const creates = right.type === "NewExpression" && this.createsClass(signs, right, info)
              || right.type === "LogicalExpression" && [right.left, right.right].some(c => c.type === "NewExpression" && this.createsClass(signs, c, info));
            if (!creates) return;
            if (this.whenEmpty(signs, n, field, info)) keeps = n;
          }
        });
        if (!keeps) {
          // return Class.field ??= new Class()
          walk(body, n => {
            if (keeps) return;
            if (n.type === "AssignmentExpression" && (n.operator === "??=" || n.operator === "||=")) {
              const field = this.staticField(signs, n.left, info);
              if (field && n.right.type === "NewExpression" && this.createsClass(signs, n.right, info)) keeps = n;
            } else if (n.type === "LogicalExpression" && (n.operator === "??" || n.operator === "||")) {
              const left = n.left;
              if (left.type === "AssignmentExpression" && this.staticField(signs, left.left, info) && left.right.type === "NewExpression" &&
                  this.createsClass(signs, left.right, info)) keeps = left;
              else if (n.right.type === "AssignmentExpression" && this.staticField(signs, n.right.left, info) && n.right.right.type === "NewExpression" &&
                       this.createsClass(signs, n.right.right, info)) keeps = n.right;
            }
          });
        }
        if (!keeps) continue;
        const returns = [];
        walk(body, n => {
          if (n.type === "ReturnStatement" && n.argument) returns.push(n.argument);
          if (n.type === "ArrowFunctionExpression") returns.push(n.body);
        });
        const returnsField = returns.some(r => {
          const f = this.staticField(signs, r, info);
          if (f) return true;
          if (r.type === "AssignmentExpression" && (r.operator === "??=" || r.operator === "||=") && this.staticField(signs, r.left, info)) return true;
          if (r.type === "LogicalExpression") return [r.left, r.right].some(c => this.staticField(signs, c, info) || (c.type === "AssignmentExpression" && this.staticField(signs, c.left, info)));
          return false;
        });
        if (!returnsField) continue;
        const newOne = [];
        walk(keeps, n => {
          if (n.type === "NewExpression" && this.createsClass(signs, n, info)) newOne.push(n);
        });
        if (newOne.length) place = newOne[0];
      }
      if (!place) continue;
      this.found.push({ info, place });
    }
  }

  join(signs) {
    for (const { info, place } of this.found) {
      signs.addGroup(info.record, "singleton", info.full, info.record.file, lineOf(place), [info.full]);
    }
  }

  createsClass(signs, node, info) {
    if (!node || node.type !== "NewExpression") return false;
    if (node.callee.type === "ThisExpression") return true;
    const name = signs.resolveName(node.callee, info.file);
    return name === info.full || (node.callee.type === "Identifier" && node.callee.name === info.local);
  }

  staticField(signs, node, info) {
    if (!node) return null;
    if (node.type === "AssignmentExpression") return this.staticField(signs, node.left, info);
    if (!isMember(node) || node.computed) return null;
    const name = propName(node.property);
    if (!name) return null;
    if (node.object.type === "ThisExpression") return info.fields.get(name)?.static ? name : name;
    if (node.object.type === "Identifier" && (node.object.name === info.local || node.object.name === info.full.split(".").pop())) return name;
    if (node.object.type === "Identifier") {
      const resolved = signs.resolveName(node.object, info.file);
      if (resolved === info.full) return name;
    }
    return null;
  }

  whenEmpty(signs, node, field, info) {
    // the assignment itself is the nullish/logical assignment, or it stands inside if (!Class.field)
    if (node.type === "AssignmentExpression" && (node.operator === "??=" || node.operator === "||=")) return true;
    let cur = node;
    let up = node.parent;
    while (up) {
      if (up.type === "IfStatement") {
        return this.mentionsField(signs, up.test, field, info);
      }
      if (up.type === "LogicalExpression" && (up.operator === "??" || up.operator === "||")) {
        return this.mentionsField(signs, up.left, field, info);
      }
      if (up.type === "ConditionalExpression") return this.mentionsField(signs, up.test, field, info);
      if (up.type === "BlockStatement" || up.type === "Program") {
        const index = up.body.indexOf(cur);
        for (let i = 0; i < index; i++) {
          const step = up.body[i];
          if (step.type === "IfStatement" && this.presentTest(signs, step.test, field, info) &&
              this.returnsFieldIn(signs, step.consequent, field, info)) return true;
        }
        break;
      }
      cur = up;
      up = up.parent;
    }
    return false;
  }

  presentTest(signs, test, field, info) {
    if (!test || (test.type === "UnaryExpression" && test.operator === "!")) return false;
    if (test.type === "BinaryExpression" && /^(==|===|!=|!==)$/.test(test.operator)) {
      const other = test.left.type === "Identifier" || test.left.type === "MemberExpression" ? test.right : test.left;
      const nullish = other.type === "NullLiteral" || (other.type === "Identifier" && other.name === "undefined");
      if (nullish) return test.operator === "!=" || test.operator === "!==";
    }
    return this.mentionsField(signs, test, field, info);
  }

  returnsFieldIn(signs, node, field, info) {
    let found = false;
    walk(node, n => {
      if (found) return false;
      if (n.type === "ReturnStatement" && n.argument && this.staticField(signs, n.argument, info) === field) found = true;
    });
    return found;
  }

  mentionsField(signs, node, field, info) {
    let found = false;
    walk(node, n => {
      if (found) return false;
      if (this.staticField(signs, n, info) === field) found = true;
    });
    return found;
  }
}

module.exports = SingletonSign;
