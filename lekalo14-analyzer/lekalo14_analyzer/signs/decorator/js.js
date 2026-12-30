"use strict";
// Decorator: a wrapper keeps the object it wraps, implements its interface, and passes
// the call on, doing its own work around it.
const { wrapperRows, joinWrappers } = require("../_shared/wrappers.js");

class DecoratorSign {
  constructor() {
    this.rows = [];
  }

  read(signs, file) {
    // the wrapper rows are classified together, then this sign writes the decorator ones
    this.rows.push(...wrapperRows(signs, file));
  }

  join(signs) {
    joinWrappers(signs, this.rows, "decorator");
  }
}

module.exports = DecoratorSign;
