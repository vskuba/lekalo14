"use strict";
// Proxy: a wrapper keeps the object it wraps and refuses, gives what it kept, or does
// the same work under another interface.
const { wrapperRows, joinWrappers } = require("../_shared/wrappers.js");

class ProxySign {
  constructor() {
    this.rows = [];
  }

  read(signs, file) {
    // the wrapper rows are classified together, then this sign writes the proxy ones
    this.rows.push(...wrapperRows(signs, file));
  }

  join(signs) {
    joinWrappers(signs, this.rows, "proxy");
  }
}

module.exports = ProxySign;
