"use strict";
// Repository: classes or interfaces that extend the repository type of a library, TypeORM's Repository
// and its kin, or three or more classes named …Repository that extend one base class named so, as in Python.
// The parents are read already, so everything is told when all classes are known.
const { lineOf, isMember, keyName, rootName } = require("../../js/signs_js.js");

const shortName = full => full.split(".").pop();
const isNamed = full => shortName(full).endsWith("Repository");

class RepositorySign {
  read() {} // the join below reads everything from the signs state

  /** The library repository type an expression names, or null. */
  libraryName(signs, file, expr) {
    const root = expr && (expr.type === "TSQualifiedName" ? expr.left.name : rootName(expr));
    if (!root || !this.isOfLibrary(signs, root, file)) return null;
    if (expr.type === "Identifier") {
      const imp = signs.imports.get(file)?.get(expr.name);
      if (imp && isNamed(imp.imported)) return signs.resolveName(expr, file);
      return null;
    }
    if (isMember(expr) && !expr.computed && expr.object.type === "Identifier") {
      const imp = signs.imports.get(file)?.get(expr.object.name);
      if (imp && (imp.imported === "*" || imp.imported === "default") && isNamed(keyName(expr.property) || ""))
        return signs.resolveName(expr, file);
    }
    if (expr.type === "TSQualifiedName" && expr.left.type === "Identifier") {
      const imp = signs.imports.get(file)?.get(expr.left.name);
      if (imp && (imp.imported === "*" || imp.imported === "default") && isNamed(expr.right.name))
        return signs.resolveName(expr, file);
    }
    return null;
  }

  join(signs) {
    this.namedBases(signs, this.libraryBases(signs));
  }

  /** Classes and interfaces that extend the repository type of a library. */
  libraryBases(signs) {
    const byBase = new Map(); // base => [{part, file, line}]
    const push = (base, part, file, line) => {
      if (!byBase.has(base)) byBase.set(base, []);
      byBase.get(base).push({ part, file, line });
    };
    for (const info of signs.classes.values()) {
      const base = this.libraryName(signs, info.file, info.node.superClass);
      if (base && isNamed(info.full)) push(base, info.full, info.file, lineOf(info.node));
    }
    for (const [file, decls] of signs.decls) {
      for (const decl of decls.values()) {
        if (decl.kind !== "interface" || !decl.node.extends || !isNamed(decl.full)) continue;
        for (const one of decl.node.extends) {
          const base = this.libraryName(signs, file, one.expression);
          if (base) push(base, decl.full, file, lineOf(decl.node));
        }
      }
    }
    const emitted = new Set();
    for (const base of [...byBase.keys()].sort()) {
      const parts = [...new Set(byBase.get(base).map(one => one.part))];
      if (parts.length < 3) continue;
      emitted.add(base);
      const first = byBase.get(base).slice().sort((a, b) => a.file < b.file ? -1 : a.file > b.file ? 1 : a.line - b.line)[0];
      const owner = signs.ownerOf(first.file);
      if (owner) signs.addGroup(owner, "repository", base, first.file, first.line, parts);
    }
    return emitted;
  }

  /** Three or more classes named …Repository below one base class named so. */
  namedBases(signs, emitted) {
    const bases = new Set();
    for (const info of signs.classes.values())
      for (const parent of info.ext) if (isNamed(parent)) bases.add(parent);
    for (const base of [...bases].sort()) {
      if (emitted.has(base)) continue;
      if (signs.above(base).some(isNamed)) continue; // the upper base tells of all of them
      const parts = signs.below(base).filter(isNamed);
      if (parts.length < 3) continue;
      const home = signs.classes.get(base) || signs.classes.get(parts[0]);
      const owner = signs.byName.get(home.full);
      if (owner) signs.addGroup(owner, "repository", base, home.file, lineOf(home.node), parts);
    }
  }
  /** Whether a name was brought in from a library, not from a file of the project. */
  isOfLibrary(signs, name, file) {
    const imported = signs.imports.get(file)?.get(name);
    return !!imported && !imported.source.startsWith(".") && !signs.paths.fileOf(file, imported.source);
  }
}

module.exports = RepositorySign;
