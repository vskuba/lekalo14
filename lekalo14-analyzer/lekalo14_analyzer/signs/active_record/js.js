"use strict";
// Active Record: an object is a row of a table and saves itself.
// The row is a class of a library base that saves its rows (Sequelize, Sequelize-Typescript,
// TypeORM, Objection) marked as a table (@Table, @Entity, static tableName, or Class.init),
// or an @Entity of its own that writes itself. A project base carries the library base.
const { lineOf, isCall, isMember, walk, keyName } = require("../../js/signs_js.js");

const SAVE_BASES = ["sequelize.Model", "sequelize-typescript.Model",
  "typeorm.BaseEntity", "objection.Model"];
const SELF_WRITES = ["save", "delete", "update", "remove", "insert"];
const HAND_WRITES = ["save", "insert", "update", "delete", "remove"];

class ActiveRecordSign {
  constructor() {
    this.found = []; // {base, part, file, line}
  }

  read(signs, file) {
    const inited = new Set();
    const tree = signs.asts.get(file);
    if (tree) walk(tree, node => {
      if (isCall(node) && isMember(node.callee) && !node.callee.computed &&
          node.callee.object.type === "Identifier" && keyName(node.callee.property) === "init")
        inited.add(node.callee.object.name);
    });
    for (const info of signs.classes.values()) {
      if (info.file !== file || info.record.kind === "abstract") continue;
      const chain = this.chain(signs, info.full);
      const base = chain.find(name => SAVE_BASES.includes(name));
      const marked = (info.node.decorators || []).some(d => {
        const mark = signs.decoratorImport(d, file);
        return mark && (mark.name === "Table" || mark.name === "Entity");
      }) || [...info.fields.values()].some(f => f.static && f.name === "tableName") || inited.has(info.local);
      if (!marked) continue;
      if (base) {
        this.found.push({ base, part: info.full, file, line: lineOf(info.node) });
      } else if (this.writesSelf(info)) {
        this.found.push({ base: "Entity", part: info.full, file, line: lineOf(info.node) });
      }
    }
  }

  /** The ancestors of a class, by full name, parents first. */
  chain(signs, name) {
    const out = [], seen = new Set(), queue = [name];
    while (queue.length) {
      const one = queue.pop();
      if (seen.has(one)) continue;
      seen.add(one);
      for (const parent of signs.heritage(one)) {
        if (!out.includes(parent)) out.push(parent);
        queue.push(parent);
      }
    }
    return out;
  }

  /** Whether a method writes the class itself to storage. */
  writesSelf(info) {
    for (const method of info.methods.values()) {
      if (!method.node || !method.node.body) continue;
      let found = false;
      walk(method.node.body, node => {
        if (found || !isCall(node)) return;
        if (isMember(node.callee) && !node.callee.computed && node.callee.object.type === "ThisExpression" && SELF_WRITES.includes(keyName(node.callee.property)))
          found = true;
        if (isMember(node.callee) && !node.callee.computed && node.arguments.length &&
            node.arguments[0].type === "ThisExpression" &&
            HAND_WRITES.includes(keyName(node.callee.property)))
          found = true;
      });
      if (found) return true;
    }
    return false;
  }

  join(signs) {
    const groups = new Map();
    for (const one of this.found) {
      if (!groups.has(one.base)) groups.set(one.base, []);
      groups.get(one.base).push(one);
    }
    for (const [base, parts] of [...groups].sort()) {
      if (parts.length < 3) continue;
      parts.sort((a, b) => a.line - b.line || a.file.localeCompare(b.file));
      const first = parts[0];
      signs.addGroup(signs.byName.get(first.part), "active_record", base, first.file, first.line,
        parts.map(one => one.part));
    }
  }

  /** An active record is no domain model and no repository: its parts leave those groups. */
  settle(signs) {
    const rows = new Set();
    for (const record of signs.records)
      for (const group of record.groups || [])
        if (group.kind === "active_record") for (const part of group.parts) rows.add(part);
    if (!rows.size) return;
    for (const record of signs.records) {
      if (!record.groups) continue;
      record.groups = record.groups.filter(group => {
        if (group.kind !== "domain_model" && group.kind !== "repository") return true;
        group.parts = group.parts.filter(part => !rows.has(part));
        return group.parts.length >= 3;
      });
    }
  }
}

module.exports = ActiveRecordSign;
