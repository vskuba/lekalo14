"use strict";
// Strategy: a table of three or more functions or classes of the project, called by a
// key.
const { lineOf, isCall, isMember, isFunction, walk, keyName, children, moduleOf } = require("../../js/signs_js.js");

const isNode = n => n && typeof n.type === "string";

class StrategySign {
  constructor() {
    this.tableList = null;
    this.found = new Map();
  }

  read(signs, file) {
    if (this.tableList === null) this.tableList = this.tables(signs);
    const tables = this.tableList;
    if (!tables.length) return;
    const tree = signs.asts.get(file);
    if (!tree) return;
    walk(tree, node => {
      if (node.type === "CallExpression" || node.type === "OptionalCallExpression" || node.type === "NewExpression") {
        const table = this.takenFrom(signs, node.callee, file, tables, node);
        if (table && !this.found.has(table)) this.found.set(table, { file, line: lineOf(node) });
      }
    });
  }

  join(signs) {
    for (const [table, where] of this.found) {
      signs.addGroup(signs.ownerOf(where.file), "strategy", table.name, where.file, where.line, table.parts);
    }
  }

  /** The full name of a table part, when it is a function or class of the project. */
  partName(signs, node, file, known) {
    if (!node) return null;
    if (node.type === "TSAsExpression" || node.type === "TSTypeAssertion") return this.partName(signs, node.expression, file, known);
    if (node.type === "Identifier" || isMember(node) || node.type === "TSQualifiedName") {
      const name = signs.resolveName(node, file);
      return name && known.has(name) ? name : null;
    }
    return null;
  }

  /** Direct bindings of one scope: name => {kind} for function, class, import or other. Nested functions keep their own. */
  bindingsFor(signs, scopeNode) {
    if (!this._bindings) this._bindings = new Map();
    if (this._bindings.has(scopeNode)) return this._bindings.get(scopeNode);
    const out = new Map();
    const put = (name, kind) => {
      if (name && !out.has(name)) out.set(name, { kind });
    };
    const collectPattern = pat => {
      if (!pat || typeof pat.type !== "string") return;
      if (pat.type === "Identifier") put(pat.name, "other");
      else if (pat.type === "AssignmentPattern") collectPattern(pat.left);
      else if (pat.type === "RestElement") collectPattern(pat.argument);
      else if (pat.type === "ObjectPattern") for (const p of pat.properties || []) collectPattern(p.value || p.key);
      else if (pat.type === "ArrayPattern") for (const e of pat.elements || []) collectPattern(e);
      else if (pat.type === "TSParameterProperty") collectPattern(pat.parameter);
    };
    if (isFunction(scopeNode)) for (const raw of scopeNode.params || []) collectPattern(raw);
    const body = scopeNode.type === "Program" ? scopeNode : scopeNode.body;
    const walkBody = node => {
      if (!isNode(node)) return;
      if (node.type === "FunctionDeclaration" && node.id) put(node.id.name, "function");
      else if (node.type === "ClassDeclaration" && node.id) put(node.id.name, "class");
      else if (node.type === "VariableDeclarator" && node.id && node.id.type === "Identifier")
        put(node.id.name, node.init && isFunction(node.init) ? "function" : node.init && node.init.type === "ClassExpression" ? "class" : "other");
      else if (node.type === "AssignmentExpression" && node.left && node.left.type === "Identifier") {
        if (node.right && isFunction(node.right)) put(node.left.name, "function");
        else if (node.right && node.right.type === "ClassExpression") put(node.left.name, "class");
      } else if ((node.type === "ImportSpecifier" || node.type === "ImportDefaultSpecifier" || node.type === "ImportNamespaceSpecifier") && node.local)
        put(node.local.name, "import");
      else if (node.type === "CatchClause" && node.param && node.param.type === "Identifier") put(node.param.name, "other");
      if (node !== scopeNode && isFunction(node)) return; // a nested function keeps its own bindings
      for (const c of children(node)) walkBody(c);
    };
    if (body) walkBody(body);
    this._bindings.set(scopeNode, out);
    return out;
  }

  /** A table part resolved by scope: an inner function hides an outer name, a local name is qualified by its scope. */
  partNameScoped(signs, node, file, known, stack) {
    if (!node) return null;
    if (node.type === "TSAsExpression" || node.type === "TSTypeAssertion" || node.type === "TSSatisfiesExpression")
      return this.partNameScoped(signs, node.expression, file, known, stack);
    if (node.type === "Identifier" && stack) {
      for (let i = stack.length - 1; i >= 0; i--) {
        const binding = stack[i].bindings.get(node.name);
        if (!binding) continue;
        if (binding.kind === "function" || binding.kind === "class") return signs.qualifiedForScope(stack[i].scopeNode, node.name, file);
        if (binding.kind === "import") break;
        return null; // a nearer binding that is no function hides the outer one
      }
    }
    return this.partName(signs, node, file, known);
  }

  /** Tables of three or more functions or classes: at module level and in the body of a function, one per scope. */
  tables(signs) {
    const known = signs.knownParts();
    const out = [];
    for (const [file, tree] of signs.asts) {
      const stack = []; // frames {scopeNode, bindings, open: Map name => table}
      const lookupOpen = name => {
        for (let i = stack.length - 1; i >= 0; i--)
          if (stack[i].bindings.has(name)) return stack[i].open.get(name) || null;
        return null;
      };
      const visit = node => {
        if (!isNode(node)) return;
        if (node.type === "Program" || isFunction(node)) {
          stack.push({ scopeNode: node, bindings: this.bindingsFor(signs, node), open: new Map() });
          for (const c of children(node)) visit(c);
          stack.pop();
          return;
        }
        if (node.type === "VariableDeclaration") {
          for (const v of node.declarations) {
            if (!v.id || v.id.type !== "Identifier" || !v.init) continue;
            const name = signs.qualifiedForScope(stack[stack.length - 1].scopeNode, v.id.name, file);
            const parts = this.tableParts(signs, v.init, file, known, stack);
            if (parts) out.push({ name, varName: v.id.name, file, parts, scopeNode: stack[stack.length - 1].scopeNode });
            else if (v.init.type === "ObjectExpression" && !v.init.properties.length) {
              const one = { name, varName: v.id.name, file, parts: [], scopeNode: stack[stack.length - 1].scopeNode, kind: "object" };
              out.push(one);
              stack[stack.length - 1].open.set(v.id.name, one);
            } else if (v.init.type === "NewExpression" && v.init.callee.type === "Identifier" && v.init.callee.name === "Map" &&
                       (!v.init.arguments[0] || (v.init.arguments[0].type === "ArrayExpression" && !v.init.arguments[0].elements.length))) {
              const one = { name, varName: v.id.name, file, parts: [], scopeNode: stack[stack.length - 1].scopeNode, kind: "map" };
              out.push(one);
              stack[stack.length - 1].open.set(v.id.name, one);
            }
          }
        } else if (node.type === "ExpressionStatement") {
          const expr = node.expression;
          if (expr.type === "AssignmentExpression" && expr.operator === "=" && isMember(expr.left) && expr.left.object.type === "Identifier") {
            const one = lookupOpen(expr.left.object.name);
            if (one && one.kind === "object") {
              const part = this.partNameScoped(signs, expr.right, file, known, stack);
              if (part) one.parts.push(part);
            }
          } else if (isCall(expr) && isMember(expr.callee) && !expr.callee.computed &&
                     keyName(expr.callee.property) === "set" && expr.callee.object.type === "Identifier" && expr.arguments.length >= 2) {
            const one = lookupOpen(expr.callee.object.name);
            if (one && one.kind === "map") {
              const part = this.partNameScoped(signs, expr.arguments[1], file, known, stack);
              if (part) one.parts.push(part);
            }
          }
        }
        for (const c of children(node)) visit(c);
      };
      visit(tree);
    }
    return out.filter(t => new Set(t.parts).size >= 3).map(t => ({ ...t, parts: [...new Set(t.parts)].sort() }));
  }

  tableParts(signs, init, file, known, stack) {
    if (!init) return null;
    while (init && (init.type === "TSAsExpression" || init.type === "TSSatisfiesExpression" ||
                    init.type === "TSNonNullExpression" || init.type === "ParenthesizedExpression")) init = init.expression;
    if (!init) return null;
    if (init.type === "CallExpression" && isMember(init.callee) && !init.callee.computed &&
        keyName(init.callee.property) === "freeze" && init.callee.object.type === "Identifier" &&
        init.callee.object.name === "Object" && init.arguments.length)
      return this.tableParts(signs, init.arguments[0], file, known, stack);
    if (init.type === "ObjectExpression") {
      if (init.properties.length < 3) return null;
      const parts = [];
      for (const p of init.properties) {
        if (p.type !== "ObjectProperty") return null;
        const one = this.partNameScoped(signs, p.value, file, known, stack);
        if (!one) return null;
        parts.push(one);
      }
      return new Set(parts).size >= 3 ? [...new Set(parts)].sort() : null;
    }
    if (init.type === "NewExpression" && init.callee.type === "Identifier" && init.callee.name === "Map") {
      const arg = init.arguments[0];
      if (!arg || arg.type !== "ArrayExpression" || arg.elements.length < 3) return null;
      const parts = [];
      for (const entry of arg.elements) {
        if (!entry || entry.type !== "ArrayExpression" || entry.elements.length < 2) return null;
        const one = this.partNameScoped(signs, entry.elements[1], file, known, stack);
        if (!one) return null;
        parts.push(one);
      }
      return new Set(parts).size >= 3 ? [...new Set(parts)].sort() : null;
    }
    return null;
  }

  dynamicKey(node) {
    if (!node) return false;
    if (node.type === "StringLiteral" || node.type === "NumericLiteral" || node.type === "BooleanLiteral" ||
        node.type === "NullLiteral" || node.type === "BigIntLiteral" || node.type === "RegExpLiteral") return false;
    if (node.type === "TemplateLiteral" && node.expressions.length === 0) return false;
    return true;
  }

  /** The table an object names from a call, resolving an identifier by the scopes around the call. */
  tableName(signs, node, file, tables, callNode) {
    while (node && (node.type === "TSAsExpression" || node.type === "TSSatisfiesExpression" ||
                    node.type === "TSNonNullExpression" || node.type === "ParenthesizedExpression")) node = node.expression;
    if (!node) return null;
    if (node.type === "Identifier" && callNode) {
      let cur = callNode.parent;
      while (cur) {
        if (isFunction(cur) || cur.type === "Program") {
          const bindings = this.bindingsFor(signs, cur);
          if (bindings.has(node.name)) {
            const one = tables.find(t => t.varName === node.name && t.scopeNode === cur);
            return one || null; // a nearer binding, table or not, hides the outer one
          }
        }
        cur = cur.parent;
      }
    }
    const name = signs.resolveName(node, file);
    if (name) {
      const one = tables.find(t => t.name === name);
      if (one) return one;
    }
    if (node.type === "Identifier") {
      const local = moduleOf(file) + "." + node.name;
      return tables.find(t => t.name === local) || null;
    }
    return null;
  }

  /** The table a call takes a part from, or null. */
  takenFrom(signs, node, file, tables, callNode) {
    while (node && (node.type === "TSAsExpression" || node.type === "TSSatisfiesExpression" ||
                    node.type === "TSNonNullExpression" || node.type === "ParenthesizedExpression")) node = node.expression;
    if (!node) return null;
    if (isMember(node) && node.computed) {
      if (!this.dynamicKey(node.property)) return null;
      return this.tableName(signs, node.object, file, tables, callNode);
    }
    if (isCall(node) && isMember(node.callee) && !node.callee.computed && keyName(node.callee.property) === "get" && node.arguments.length) {
      if (!this.dynamicKey(node.arguments[0])) return null;
      return this.tableName(signs, node.callee.object, file, tables, callNode);
    }
    return null;
  }
}

module.exports = StrategySign;
