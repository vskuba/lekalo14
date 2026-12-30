"use strict";
// Chain of Responsibility: a wrapper keeps the next link, asks whether it has one, and
// passes the call on.
const { wrapperRows, joinWrappers } = require("../_shared/wrappers.js");

class ChainOfResponsibilitySign {
  constructor() {
    this.rows = [];
  }

  read(signs, file) {
    // the wrapper rows are classified together, then this sign writes the chain ones
    this.rows.push(...wrapperRows(signs, file));
  }

  join(signs) {
    joinWrappers(signs, this.rows, "chain_of_responsibility");
  }
}

module.exports = ChainOfResponsibilitySign;
