"use strict";
// Iterator: a class walks its own items through Symbol.iterator or Symbol.asyncIterator.
const { lineOf, isMember, walk, propName } = require("../../js/signs_js.js");

class IteratorSign {
  constructor() {
    this.found = []; // {info, line}
  }

  read(signs, file) {
    for (const info of signs.classes.values()) {
      if (info.file !== file) continue;
      for (const one of info.symbolMethods) {
        if (one.static || !one.node) continue;
        const body = one.node.body;
        if (!body) continue;
        let own = false;
        walk(body, n => {
          if (own) return false;
          if (isMember(n) && n.object.type === "ThisExpression" && propName(n.property)) own = true;
        });
        if (!own) continue;
        this.found.push({ info, line: lineOf(one.node) });
        break;
      }
    }
  }

  join(signs) {
    for (const { info, line } of this.found) {
      signs.addGroup(info.record, "iterator", info.full, info.record.file, line, [info.full]);
    }
  }
}

module.exports = IteratorSign;
