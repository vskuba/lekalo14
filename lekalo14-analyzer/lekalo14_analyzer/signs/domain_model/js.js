"use strict";
// Domain Model: classes a mapper keeps, marked by the mapper itself, the import resolved:
//   TypeORM: @Entity() on the class;
//   Sequelize: a class extends Model, or sequelize.define('name', ...) on an instance of Sequelize;
//   Mongoose: model('name', schema) on mongoose.
// One find for a mapper, three or more.
const { lineOf, isCall, isMember, walk, keyName, moduleOf } = require("../../js/signs_js.js");

class DomainModelSign {
  constructor() {
    this.found = []; // {framework, part, file, line}
  }

  read(signs, file) {
    this.readClasses(signs, file);
    this.readCalls(signs, file);
  }

  readClasses(signs, file) {
    for (const info of signs.classes.values()) {
      if (info.file !== file) continue;
      if ((info.node.decorators || []).some(d => {
        const mark = signs.decoratorImport(d, file);
        return mark && mark.source === "typeorm" && mark.name === "Entity";
      })) this.found.push({ framework: "typeorm", part: info.full, file, line: lineOf(info.node) });
      else if (info.node.superClass && this.importedFrom(signs, file, info.node.superClass, "sequelize", ["Model"]))
        this.found.push({ framework: "sequelize", part: info.full, file, line: lineOf(info.node) });
    }
  }

  readCalls(signs, file) {
    const tree = signs.asts.get(file);
    if (!tree) return;
    const instances = new Set(); // local names of `new Sequelize(...)` in this file
    walk(tree, node => {
      if (node.type === "VariableDeclarator" && node.id && node.id.type === "Identifier" && node.init && node.init.type === "NewExpression" &&
          this.importedFrom(signs, file, node.init.callee, "sequelize", ["Sequelize"])) instances.add(node.id.name);
    });
    walk(tree, node => {
      if (!isCall(node) || !node.arguments.length || node.arguments[0].type !== "StringLiteral") return;
      if (isMember(node.callee) && !node.callee.computed && node.callee.object.type === "Identifier") {
        if (keyName(node.callee.property) === "define" &&
            (instances.has(node.callee.object.name) || this.importedFrom(signs, file, node.callee.object, "sequelize", ["default", "*"])))
          this.found.push({ framework: "sequelize", part: this.named(node, file), file, line: lineOf(node) });
        if (keyName(node.callee.property) === "model" && this.importedFrom(signs, file, node.callee.object, "mongoose", ["default", "*"]))
          this.found.push({ framework: "mongoose", part: this.named(node, file), file, line: lineOf(node) });
      } else if (node.callee.type === "Identifier" && this.importedFrom(signs, file, node.callee, "mongoose", ["model"]))
        this.found.push({ framework: "mongoose", part: this.named(node, file), file, line: lineOf(node) });
    });
  }

  /** The part of a define/model call: the variable it is given to, or the model name itself. */
  named(node, file) {
    const parent = node.parent;
    if (parent && parent.type === "VariableDeclarator" && parent.id && parent.id.type === "Identifier" && parent.init === node)
      return moduleOf(file) + "." + parent.id.name;
    return moduleOf(file) + "." + node.arguments[0].value;
  }

  /** Whether an expression is a name brought in from a source: `Model` of sequelize, `mongoose` itself, and the like. */
  importedFrom(signs, file, expr, source, names) {
    if (!expr) return false;
    if (expr.type === "Identifier") {
      const imp = signs.imports.get(file)?.get(expr.name);
      return !!imp && imp.source === source && (names.includes(imp.imported) || (imp.imported === "*" && names.includes("*")));
    }
    if (isMember(expr) && !expr.computed && expr.object.type === "Identifier") {
      const imp = signs.imports.get(file)?.get(expr.object.name);
      return !!imp && imp.source === source && (imp.imported === "*" || imp.imported === "default") && names.includes(keyName(expr.property));
    }
    return false;
  }

  join(signs) {
    const byMapper = new Map(); // framework => [{part, file, line}]
    for (const one of this.found) {
      if (!byMapper.has(one.framework)) byMapper.set(one.framework, []);
      byMapper.get(one.framework).push(one);
    }
    for (const framework of [...byMapper.keys()].sort()) {
      const parts = [...new Set(byMapper.get(framework).map(one => one.part))];
      if (parts.length < 3) continue;
      const first = byMapper.get(framework).slice().sort((a, b) => a.file < b.file ? -1 : a.file > b.file ? 1 : a.line - b.line)[0];
      const owner = signs.ownerOf(first.file);
      if (owner) signs.addGroup(owner, "domain_model", framework, first.file, first.line, parts);
    }
  }
}

module.exports = DomainModelSign;
