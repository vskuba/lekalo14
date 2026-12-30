"use strict";
// Factory method: a parent method calls its own method, and three or more children
// return a new object of the project from it.
const { lineOf, isCall, isMember, walk, keyName } = require("../../js/signs_js.js");

class FactoryMethodSign {
  constructor() {
    this.classes = new Map(); // full => {info, calledBy, methods}
  }

  read(signs, file) {
    for (const info of signs.classes.values()) {
      if (info.file !== file) continue;
      const calledBy = new Map(); // method name => line of a call on this
      const read = body => {
        if (!body) return;
        walk(body, call => {
          if (!isCall(call) || !isMember(call.callee) || call.callee.computed) return;
          if (call.callee.object.type !== "ThisExpression") return;
          const name = keyName(call.callee.property);
          if (!name) return;
          if (!calledBy.has(name)) calledBy.set(name, lineOf(call));
        });
      };
      for (const method of info.methods.values()) {
        if (!method.node || method.noBody) continue;
        read(method.node.body);
      }
      if (info.ctor) read(info.ctor.body);
      const methods = new Map();
      for (const method of info.methods.values()) {
        if (!method.node || method.noBody) continue;
        const body = method.node.body;
        if (!body) continue;
        const made = [];
        let bad = false;
        let returns = 0;
        walk(body, n => {
          if (n.type !== "ReturnStatement") return;
          returns++;
          const value = n.argument;
          if (!value || value.type !== "NewExpression") {
            bad = true;
            return;
          }
          const name = signs.resolveName(value.callee, info.file);
          if (!name || !signs.classes.has(name)) bad = true;
          else made.push(name);
        });
        methods.set(method.name, { made, bad, returns });
      }
      this.classes.set(info.full, { info, calledBy, methods });
    }
  }

  join(signs) {
    const rows = new Map(); // parent::method -> {parent, method, line, parts}
    for (const fact of this.classes.values()) {
      const info = fact.info;
      for (const [method, made] of fact.methods) {
        if (!made.returns || made.bad || !made.made.length) continue;
        for (const parent of signs.above(info.full)) {
          const parentInfo = signs.classes.get(parent);
          if (!parentInfo) continue;
          if (!parentInfo.methods.has(method)) continue;
          const line = this.classes.get(parent)?.calledBy.get(method);
          if (line === undefined) continue;
          const key = parent + "::" + method;
          if (!rows.has(key)) rows.set(key, { parent, method, line, parts: new Set(), file: parentInfo.file });
          rows.get(key).parts.add(info.full);
        }
      }
    }
    for (const one of rows.values()) {
      if (one.parts.size < 3) continue;
      const owner = signs.byName.get(one.parent);
      signs.addGroup(owner, "factory_method", one.parent + "::" + one.method, one.file, one.line, [...one.parts]);
    }
  }
}

module.exports = FactoryMethodSign;
