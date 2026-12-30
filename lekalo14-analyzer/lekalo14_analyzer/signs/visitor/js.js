"use strict";
// Visitor: a method receives the visitor as a parameter and calls visitX(this) on it.
const { lineOf, isCall, isMember, walk, keyName } = require("../../js/signs_js.js");
const { joinWrappers } = require("../_shared/wrappers.js");

class VisitorSign {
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
        const params = new Set();
        for (const raw of method.node.params || []) {
          let p = raw;
          if (p.type === "AssignmentPattern") p = p.left;
          if (p.type === "TSParameterProperty") p = p.parameter;
          if (p.type === "Identifier") params.add(p.name);
        }
        const seen = new Set();
        walk(body, call => {
          if (!isCall(call) || !isMember(call.callee) || call.callee.computed) return;
          const visitor = call.callee.object;
          if (!visitor || visitor.type !== "Identifier" || !params.has(visitor.name)) return;
          const name = keyName(call.callee.property);
          if (!name || !name.startsWith("visit")) return;
          if (!call.arguments.length || call.arguments[0].type !== "ThisExpression") return;
          const key = visitor.name + ":" + lineOf(call);
          if (seen.has(key)) return;
          seen.add(key);
          this.rows.push({ kind: "visitor", class: info.full, of_type: null, file: info.file, line: lineOf(call), same: [method.name] });
        });
      }
    }
  }

  join(signs) {
    joinWrappers(signs, this.rows);
  }
}

module.exports = VisitorSign;
