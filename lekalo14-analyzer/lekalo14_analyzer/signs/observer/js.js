"use strict";
// Observer: a holder of functions gets subscribers and walks them to notify. A
// subscriber can leave, or the notify passes an event and the holder is not emptied.
const { lineOf, isCall, isMember, isFunction, walk, keyName, propName, children } = require("../../js/signs_js.js");

const isNode = n => n && typeof n.type === "string";

class ObserverSign {
  constructor() {
    this.groups = []; // {file, line, name, parts, unsubscribe}
  }

  read(signs, file) {
    const tree = signs.asts.get(file);
    if (!tree) return;
    const holders = [];
    const kindOf = init => {
      if (!init) return null;
      if (init.type === "NewExpression" && init.callee.type === "Identifier" && !init.arguments.length)
        return init.callee.name === "Set" ? "set" : init.callee.name === "Map" ? "map" : null;
      if (init.type === "ArrayExpression" && !init.elements.length) return "array";
      if (init.type === "ObjectExpression" && !init.properties.length) return "object";
      return null;
    };
    const stack = [];
    const visit = node => {
      if (!isNode(node)) return;
      if (node.type === "Program" || isFunction(node)) {
        stack.push(node);
        for (const c of children(node)) visit(c);
        stack.pop();
        return;
      }
      if (node.type === "VariableDeclaration")
        for (const v of node.declarations)
          if (v.id && v.id.type === "Identifier" && kindOf(v.init))
            holders.push({ name: signs.qualifiedForScope(stack[stack.length - 1], v.id.name, file), varName: v.id.name, file, scopeNode: stack[stack.length - 1], kind: kindOf(v.init) });
      for (const c of children(node)) visit(c);
    };
    visit(tree);
    for (const info of signs.classes.values()) {
      if (info.file !== file) continue;
      const seen = new Set();
      const addField = (name, init) => {
        if (!name || seen.has(name) || !kindOf(init)) return;
        seen.add(name);
        holders.push({ name: info.full + "." + name, varName: name, file, scopeNode: info.node, kind: kindOf(init), classInfo: info });
      };
      for (const [name, field] of info.fields) addField(name, field.value);
      if (info.ctor && info.ctor.body)
        walk(info.ctor.body, n => {
          if (n.type === "AssignmentExpression" && n.operator === "=" && isMember(n.left) && !n.left.computed && n.left.object.type === "ThisExpression")
            addField(propName(n.left.property), n.right);
        });
    }
    if (!holders.length) return;
    const functions = [];
    walk(tree, n => { if (isFunction(n)) functions.push(n); });
    for (const holder of holders) {
      const subscribes = [], notifies = [], unsubs = [];
      for (const fn of functions) {
        if (!this.holderInScope(fn, holder)) continue;
        const sub = this.isSubscribe(signs, fn, holder, holders);
        if (sub) subscribes.push({ fn, ...sub });
        const note = this.isNotify(signs, fn, holder, holders);
        if (note) notifies.push({ fn, ...note, emptied: this.holderEmptied(signs, fn, holder, holders) });
        if (this.isUnsubscribe(signs, fn, holder, holders)) unsubs.push(fn);
      }
      // a subscriber can leave, or the notify passes an event and the holder is not emptied;
      // objects need a leaving subscriber, a function holder needs one of the two
      const proved = subscribes.some(s => notifies.some(n => n.fn !== s.fn &&
        ((n.direct && s.functionArg && (unsubs.length || (n.hasArg && !n.emptied))) ||
         (!n.direct && s.paramArg && unsubs.length && n.hasArg))));
      if (!proved) continue;
      const owner = signs.ownerOf(file);
      if (!owner) continue;
      const parts = [...new Set([...subscribes, ...notifies].map(x => signs.functionName(x.fn, file)))].map(n => [n, file]);
      this.groups.push({ file, line: lineOf(notifies[0].node), name: holder.name, parts, unsubscribe: unsubs.length > 0 });
    }
  }

  join(signs) {
    for (const one of this.groups) {
      const owner = signs.ownerOf(one.file);
      if (!owner) continue;
      signs.addGroup(owner, "observer", one.name, one.file, one.line, one.parts);
      if (one.unsubscribe) {
        const group = owner.groups[owner.groups.length - 1];
        if (group && group.kind === "observer" && group.name === one.name) group.unsubscribe = true;
      }
    }
  }

  /** Identifier names bound by a function's parameters. */
  paramNames(fn) {
    const out = new Set();
    const collect = pat => {
      if (!pat || typeof pat.type !== "string") return;
      if (pat.type === "Identifier") out.add(pat.name);
      else if (pat.type === "AssignmentPattern") collect(pat.left);
      else if (pat.type === "RestElement") collect(pat.argument);
      else if (pat.type === "ObjectPattern") for (const p of pat.properties || []) collect(p.value || p.key);
      else if (pat.type === "ArrayPattern") for (const e of pat.elements || []) collect(e);
      else if (pat.type === "TSParameterProperty") collect(pat.parameter);
    };
    for (const raw of fn.params || []) collect(raw);
    return out;
  }

  /** Visit a statement or body, never going into a nested function. */
  traverseBody(root, see) {
    const visit = node => {
      if (!isNode(node)) return;
      if (node !== root && isFunction(node)) return;
      see(node);
      for (const c of children(node)) visit(c);
    };
    visit(root);
  }

  /** Functions made in a function itself: declarations and variables holding a function. */
  localFunctionNames(signs, fn) {
    const out = new Set();
    signs.ownWalk(fn, node => {
      if (node.type === "FunctionDeclaration" && node.id) out.add(node.id.name);
      else if (node.type === "VariableDeclarator" && node.id && node.id.type === "Identifier" && node.init && isFunction(node.init)) out.add(node.id.name);
    });
    return out;
  }

  /** The function a local name stands for in a function, or null. */
  findLocalFunction(signs, fn, name) {
    let found = null;
    signs.ownWalk(fn, node => {
      if (found) return;
      if (node.type === "FunctionDeclaration" && node.id && node.id.name === name) found = node;
      else if (node.type === "VariableDeclarator" && node.id && node.id.type === "Identifier" && node.id.name === name && node.init && isFunction(node.init)) found = node.init;
    });
    return found;
  }

  /** Aliases taken from a holder in a function and in the functions around it, innermost first. */
  observerContext(signs, fn) {
    const aliases = new Map();
    const chain = [fn];
    let cur = fn.parent;
    while (cur) {
      if (isFunction(cur)) chain.push(cur);
      cur = cur.parent;
    }
    for (const scopeFn of chain)
      signs.ownWalk(scopeFn, node => {
        if (node.type === "VariableDeclarator" && node.id && node.id.type === "Identifier" && node.init && !aliases.has(node.id.name)) aliases.set(node.id.name, node.init);
        else if (node.type === "AssignmentExpression" && node.operator === "=" && node.left && node.left.type === "Identifier" && !aliases.has(node.left.name))
          aliases.set(node.left.name, node.right);
      });
    return { aliases, params: this.paramNames(fn), localFuncs: this.localFunctionNames(signs, fn) };
  }

  /** The holder an expression goes through: the holder itself, an alias, .get(key), holder[key], Array.from(...) or [...x]. */
  resolveHolderSource(signs, node, holders, ctx, seen = new Set()) {
    while (node && (node.type === "TSAsExpression" || node.type === "TSSatisfiesExpression" || node.type === "TSNonNullExpression" || node.type === "ParenthesizedExpression"))
      node = node.expression;
    if (!node) return null;
    if (node.type === "Identifier") {
      if (ctx.aliases.has(node.name) && !seen.has(node.name)) {
        seen.add(node.name);
        const through = this.resolveHolderSource(signs, ctx.aliases.get(node.name), holders, ctx, seen);
        if (through) return through;
      }
      if (ctx.params.has(node.name)) return null;
      return holders.find(h => h.varName === node.name && !h.classInfo) || null;
    }
    if (isMember(node) && node.object.type === "ThisExpression" && !node.computed) {
      const name = propName(node.property);
      return holders.find(h => h.classInfo && h.varName === name) || null;
    }
    if (isMember(node) && node.computed) return this.resolveHolderSource(signs, node.object, holders, ctx, seen);
    if (isCall(node) && isMember(node.callee) && !node.callee.computed) {
      const method = keyName(node.callee.property);
      if (method === "get" || method === "values") return this.resolveHolderSource(signs, node.callee.object, holders, ctx, seen);
      if (method === "from" && node.callee.object.type === "Identifier" && node.callee.object.name === "Array" && node.arguments.length)
        return this.resolveHolderSource(signs, node.arguments[0], holders, ctx, seen);
    }
    if (node.type === "ArrayExpression") {
      const spread = (node.elements || []).find(e => e && e.type === "SpreadElement");
      if (spread) return this.resolveHolderSource(signs, spread.argument, holders, ctx, seen);
    }
    return null;
  }

  isFunctionArg(node, ctx) {
    if (isFunction(node)) return true;
    if (node && node.type === "Identifier") return ctx.params.has(node.name) || ctx.localFuncs.has(node.name);
    return false;
  }

  /** A function that puts a function or an object of its own into the holder. */
  isSubscribe(signs, fn, holder, holders) {
    const ctx = this.observerContext(signs, fn);
    let found = null;
    signs.ownWalk(fn, node => {
      if (found || !isCall(node) || !isMember(node.callee) || node.callee.computed) return;
      const method = keyName(node.callee.property);
      let arg = null;
      if ((method === "add" || method === "push") && node.arguments.length >= 1) arg = node.arguments[0];
      else if (method === "set" && node.arguments.length >= 2) arg = node.arguments[1];
      if (arg && this.resolveHolderSource(signs, node.callee.object, holders, ctx) === holder &&
          (isFunction(arg) || (arg.type === "Identifier" && (ctx.params.has(arg.name) || ctx.localFuncs.has(arg.name)))))
        found = { node, functionArg: this.isFunctionArg(arg, ctx), paramArg: arg.type === "Identifier" && ctx.params.has(arg.name) };
    });
    return found;
  }

  /** A body that calls a loop variable for every element, without handing the result on or taking elements out. */
  notifyBody(signs, body, loopVar, holder, holders, ctx) {
    const direct = [], methods = [];
    let chain = false, takesOut = false;
    const isVarCall = callee => callee.type === "Identifier" && callee.name === loopVar
      || isMember(callee) && !callee.computed && /^(apply|call)$/.test(keyName(callee.property) || "") && callee.object.type === "Identifier" && callee.object.name === loopVar;
    const isEmptyArg = arg => arg.type === "Identifier" && arg.name === "undefined"
      || arg.type === "Literal" && arg.value === null
      || arg.type === "UnaryExpression" && arg.operator === "void";
    this.traverseBody(body, node => {
      if (isCall(node)) {
        if (isVarCall(node.callee)) direct.push(node);
        else if (isMember(node.callee) && !node.callee.computed && node.callee.object.type === "Identifier" && node.callee.object.name === loopVar)
          methods.push(node);
        if (isMember(node.callee) && !node.callee.computed && /^(shift|pop|splice)$/.test(keyName(node.callee.property) || "") &&
            this.resolveHolderSource(signs, node.callee.object, holders, ctx) === holder) takesOut = true;
      }
      if (node.type === "AssignmentExpression" && node.right && isCall(node.right) && isVarCall(node.right.callee)) chain = true;
    });
    if (chain || takesOut) return null;
    const hasArg = calls => calls.some(call => call.arguments.some(arg => !isEmptyArg(arg)));
    if (direct.length) return { direct: true, method: null, hasArg: hasArg(direct) };
    const names = [...new Set(methods.map(call => keyName(call.callee.property)))];
    if (methods.length && names.length === 1) return { direct: false, method: names[0], hasArg: hasArg(methods) };
    return null;
  }

  /** A function that walks the holder and calls every element it keeps. */
  isNotify(signs, fn, holder, holders) {
    const ctx = this.observerContext(signs, fn);
    let found = null;
    signs.ownWalk(fn, node => {
      if (found) return;
      if (node.type === "ForOfStatement") {
        if (this.resolveHolderSource(signs, node.right, holders, ctx) !== holder) return;
        let loopVar = null;
        if (node.left.type === "VariableDeclaration" && node.left.declarations.length === 1 && node.left.declarations[0].id.type === "Identifier")
          loopVar = node.left.declarations[0].id.name;
        else if (node.left.type === "Identifier") loopVar = node.left.name;
        const info = loopVar && this.notifyBody(signs, node.body, loopVar, holder, holders, ctx);
        if (info) found = { node, ...info };
        return;
      }
      if (isCall(node) && isMember(node.callee) && !node.callee.computed && keyName(node.callee.property) === "forEach" && node.arguments.length) {
        if (this.resolveHolderSource(signs, node.callee.object, holders, ctx) !== holder) return;
        let callback = node.arguments[0];
        if (!isFunction(callback) && callback.type === "Identifier") callback = this.findLocalFunction(signs, fn, callback.name);
        if (!callback || !isFunction(callback)) return;
        const first = callback.params && callback.params[0];
        if (!first || first.type !== "Identifier") return;
        const info = this.notifyBody(signs, callback.body, first.name, holder, holders, ctx);
        if (info) found = { node, ...info };
      }
    });
    return found;
  }

  /** Whether a function empties the holder: clear(), length = 0, or writing back an empty array. */
  holderEmptied(signs, fn, holder, holders) {
    const ctx = this.observerContext(signs, fn);
    let emptied = false;
    walk(fn, node => {
      if (emptied) return;
      if (isCall(node) && isMember(node.callee) && !node.callee.computed && keyName(node.callee.property) === "clear" &&
          this.resolveHolderSource(signs, node.callee.object, holders, ctx) === holder) emptied = true;
      if (node.type === "AssignmentExpression" && node.operator === "=") {
        if (isMember(node.left) && !node.left.computed && keyName(node.left.property) === "length" && node.right.type === "NumericLiteral" && node.right.value === 0 &&
            this.resolveHolderSource(signs, node.left.object, holders, ctx) === holder) emptied = true;
        if (node.right.type === "ArrayExpression" && !node.right.elements.length && this.resolveHolderSource(signs, node.left, holders, ctx) === holder) emptied = true;
      }
    });
    return emptied;
  }

  /** A function that takes one subscriber out of the holder: delete by the function or by a Map key, splice by indexOf, or a filter written back. */
  isUnsubscribe(signs, fn, holder, holders) {
    const ctx = this.observerContext(signs, fn);
    let found = false;
    const leavesInFilter = callback => {
      if (!isFunction(callback) || !callback.params.length || callback.params[0].type !== "Identifier") return false;
      const param = callback.params[0].name;
      let leaves = false;
      this.traverseBody(callback.body, node => {
        if (leaves || node.type !== "BinaryExpression") return;
        const one = n => n.type === "Identifier" && n.name === param;
        const other = n => n.type === "Identifier";
        if ((node.operator === "!==" || node.operator === "!=") && ((one(node.left) && other(node.right)) || (one(node.right) && other(node.left)))) leaves = true;
        if (node.operator === "instanceof" && one(node.left) && other(node.right)) leaves = true;
      });
      return leaves;
    };
    signs.ownWalk(fn, node => {
      if (found) return;
      if (isCall(node) && isMember(node.callee) && !node.callee.computed) {
        const method = keyName(node.callee.property);
        if (method === "delete" && node.arguments.length === 1 && node.arguments[0].type === "Identifier" &&
            this.resolveHolderSource(signs, node.callee.object, holders, ctx) === holder) found = true;
        if (method === "splice" && node.arguments.length >= 2 && node.arguments[1].type === "NumericLiteral" && node.arguments[1].value === 1 &&
            isCall(node.arguments[0]) && isMember(node.arguments[0].callee) && !node.arguments[0].callee.computed &&
            keyName(node.arguments[0].callee.property) === "indexOf" && node.arguments[0].arguments.length === 1 && node.arguments[0].arguments[0].type === "Identifier" &&
            this.resolveHolderSource(signs, node.callee.object, holders, ctx) === holder && this.resolveHolderSource(signs, node.arguments[0].callee.object, holders, ctx) === holder) found = true;
        return;
      }
      if (node.type === "AssignmentExpression" && node.operator === "=" && node.right && isCall(node.right) && isMember(node.right.callee) && !node.right.callee.computed &&
          keyName(node.right.callee.property) === "filter" && this.resolveHolderSource(signs, node.right.callee.object, holders, ctx) === holder &&
          this.resolveHolderSource(signs, node.left, holders, ctx) === holder) {
        let callback = node.right.arguments[0];
        if (callback && !isFunction(callback) && callback.type === "Identifier") callback = this.findLocalFunction(signs, fn, callback.name);
        if (leavesInFilter(callback)) found = true;
      }
    });
    return found;
  }

  holderInScope(fn, holder) {
    let cur = fn;
    while (cur) {
      if (cur === holder.scopeNode) return true;
      cur = cur.parent;
    }
    return false;
  }
}

module.exports = ObserverSign;
