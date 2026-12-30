"use strict";
// Provider: a context made by createContext is given out as a Provider and read
// elsewhere. Vue provide/inject with the same key is the same sign.
const { lineOf, isCall, isMember, isFunction, walk, keyName, moduleOf } = require("../../js/signs_js.js");

class ProviderSign {
  constructor() {
    this.contexts = new Map(); // full name => file it is made in
    this.found = new Map(); // key => {name, providers, readers, needsContext}
  }

  read(signs, file) {
    const tree = signs.asts.get(file);
    if (!tree) return;
    walk(tree, node => {
      if (node.type === "VariableDeclarator" && node.id && node.id.type === "Identifier" && this.isCreateContextCall(signs, node.init, file))
        this.contexts.set(moduleOf(file) + "." + node.id.name, file);
      else if (node.type === "AssignmentExpression" && node.operator === "=" && node.left && node.left.type === "Identifier" && this.isCreateContextCall(signs, node.right, file))
        this.contexts.set(moduleOf(file) + "." + node.left.name, file);
    });
    walk(tree, node => {
      if (node.type === "JSXOpeningElement") {
        const name = node.name;
        const hasValue = node.attributes.some(a => a.type === "JSXAttribute" && a.name.name === "value");
        if (name.type === "JSXMemberExpression" && name.object.type === "JSXIdentifier") {
          const key = this.contextKeyName(signs, name.object.name, file);
          if (!key) return;
          if (name.property.name === "Provider" && hasValue) this.put(signs, key, key, "provider", node, file, true);
          else if (name.property.name === "Consumer") this.put(signs, key, key, "reader", node, file, true);
        } else if (name.type === "JSXIdentifier") {
          const key = this.contextKeyName(signs, name.name, file);
          if (key && hasValue) this.put(signs, key, key, "provider", node, file, true);
        }
        return;
      }
      if (!isCall(node)) return;
      if (this.isReactHook(signs, node.callee, file, "useContext") || this.isReactHook(signs, node.callee, file, "use")) {
        if (node.arguments.length && node.arguments[0].type === "Identifier") {
          const key = this.contextKey(signs, node.arguments[0], file);
          if (key) this.put(signs, key, key, "reader", node, file, true);
        }
        return;
      }
      if (this.isReactHook(signs, node.callee, file, "createElement") && node.arguments.length) {
        const first = node.arguments[0];
        if (isMember(first) && !first.computed && keyName(first.property) === "Provider" && first.object.type === "Identifier") {
          const key = this.contextKey(signs, first.object, file);
          if (key) {
            const props = node.arguments[1];
            if (!props || props.type !== "ObjectExpression" || props.properties.some(p => p.type === "ObjectProperty" && keyName(p.key) === "value")) this.put(signs, key, key, "provider", node, file, true);
          }
        }
        return;
      }
      if (node.callee.type === "Identifier" && (node.callee.name === "provide" || node.callee.name === "inject") && node.arguments.length) {
        const key = this.constantString(signs, node.arguments[0], file);
        if (key) this.put(signs, "vue:" + key, key, node.callee.name === "provide" ? "provider" : "reader", node, file, false);
      }
    });
  }

  join(signs) {
    for (const [key, entry] of this.found) {
      if (entry.needsContext && !this.contexts.has(key)) continue;
      if (!entry.providers.length || !entry.readers.length) continue;
      if (!entry.providers.some(p => entry.readers.some(r => r.fn !== p.fn))) continue;
      const first = entry.providers[0];
      const owner = signs.ownerOf(first.file);
      if (!owner) continue;
      const parts = [...new Set([...entry.providers, ...entry.readers].map(x => x.fn + "\n" + x.file))].map(s => s.split("\n"));
      const name = key.startsWith("vue:") ? moduleOf(first.file) + "." + key.slice(4) : key;
      signs.addGroup(owner, "provider", name, first.file, first.line, parts);
    }
  }

  put(signs, key, name, role, node, file, needsContext) {
    if (!this.found.has(key)) this.found.set(key, { name, providers: [], readers: [], needsContext });
    else if (needsContext) this.found.get(key).needsContext = true;
    const fn = this.enclosingFunction(node);
    if (!fn) return;
    const entry = { fn: signs.functionName(fn, file), file, line: lineOf(node) };
    const list = role === "provider" ? this.found.get(key).providers : this.found.get(key).readers;
    if (!list.some(x => x.fn === entry.fn && x.file === entry.file)) list.push(entry);
  }

  enclosingFunction(node) {
    let cur = node && node.parent;
    while (cur && !isFunction(cur)) cur = cur.parent;
    return cur;
  }

  /** The full name of a context identifier in a file, following its import. */
  contextKey(signs, node, file) {
    if (!node || node.type !== "Identifier") return null;
    return this.contextKeyName(signs, node.name, file);
  }

  contextKeyName(signs, name, file) {
    const imported = signs.imports.get(file)?.get(name);
    if (imported) return signs.resolveImport(file, imported) || moduleOf(file) + "." + name;
    return moduleOf(file) + "." + name;
  }

  /** Whether a call name is a React hook brought in from react, as `useContext` or `React.useContext`. */
  isReactHook(signs, callee, file, hook) {
    if (callee.type === "Identifier") {
      const imp = signs.imports.get(file)?.get(callee.name);
      return !!imp && (imp.source === "react" || imp.source.endsWith("/react")) && imp.imported === hook;
    }
    if (isMember(callee) && !callee.computed && keyName(callee.property) === hook) {
      if (callee.object.type === "Identifier") {
        const imp = signs.imports.get(file)?.get(callee.object.name);
        return !!imp && (imp.source === "react" || imp.source.endsWith("/react")) && (imp.imported === "default" || imp.imported === "*");
      }
      if (isCall(callee.object) && callee.object.callee.type === "Identifier" && callee.object.callee.name === "require" &&
          callee.object.arguments.length && callee.object.arguments[0].type === "StringLiteral" &&
          (callee.object.arguments[0].value === "react" || callee.object.arguments[0].value.endsWith("/react"))) return true;
    }
    return false;
  }

  isCreateContextCall(signs, node, file) {
    return isCall(node) && (this.isReactHook(signs, node.callee, file, "createContext"));
  }

  /** The constant string a node stands for: a literal, or a variable holding one in the same file. */
  constantString(signs, node, file) {
    if (!node) return null;
    if (node.type === "StringLiteral") return node.value;
    if (node.type === "Identifier") {
      let found = null;
      const tree = signs.asts.get(file);
      if (tree) walk(tree, n => {
        if (!found && n.type === "VariableDeclarator" && n.id && n.id.type === "Identifier" && n.id.name === node.name && n.init && n.init.type === "StringLiteral") found = n.init.value;
      });
      return found;
    }
    return null;
  }
}

module.exports = ProviderSign;
