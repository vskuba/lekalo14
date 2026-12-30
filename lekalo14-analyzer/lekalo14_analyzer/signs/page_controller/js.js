"use strict";
// Page Controller: a function answers one request of a web framework. The code says so itself:
//   Express, Fastify, Koa router and Hono: router.get('/shops', handler) on an object made by the
//   framework, also one brought in from another file of the project;
//   NestJS: @Get() and its kin on a method of a class marked @Controller;
//   GraphQL: @Query and its kin on a method of a class marked @Resolver, the marks from the same
//   module as the resolver (NestJS GraphQL or type-graphql); a @ResolveField is a field of another type;
//   Next.js: an exported GET, POST and kin in app/**/route.ts.
// One find for a framework, the handlers are its parts; three or more. A name ending with Controller proves nothing.
const { lineOf, isCall, isMember, isFunction, walk, keyName, moduleOf, rootName } = require("../../js/signs_js.js");

const WAYS = new Set(["get", "post", "put", "patch", "delete", "head", "options", "all"]);
const NEST_WAYS = new Set(["Get", "Post", "Put", "Patch", "Delete", "Head", "Options", "All"]);
const NEXT_WAYS = new Set(["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]);
const GRAPHQL_MODULES = { "@nestjs/graphql": "nestjs-graphql", "type-graphql": "type-graphql" };
const GRAPHQL_WAYS = new Set(["Query", "Mutation", "Subscription"]);
const IS_PATH = n => !!n && (n.type === "StringLiteral" || n.type === "TemplateLiteral");

class PageControllerSign {
  constructor() {
    this.routers = new Map(); // full name of a router -> the framework it is made of
    this.registrations = []; // {receiver, file, node} of a router.METHOD(...) call, resolved in join
    this.handlers = []; // {framework, part, file, line}
  }

  read(signs, file) {
    this.readRouters(signs, file);
    this.readRegistrations(signs, file);
    this.readNest(signs, file);
    this.readGraphQL(signs, file);
    this.readNext(signs, file);
  }

  /** The routers this file makes: `express()`, `express.Router()`, `fastify()`, `new Fastify()`, `Router()` of koa-router, `new Hono()`. */
  readRouters(signs, file) {
    const tree = signs.asts.get(file);
    if (!tree) return;
    for (const stmt of tree.body) {
      const one = (stmt.type === "ExportNamedDeclaration" || stmt.type === "ExportDefaultDeclaration") && stmt.declaration ? stmt.declaration : stmt;
      if (one.type === "VariableDeclaration")
        for (const v of one.declarations)
          if (v.id && v.id.type === "Identifier" && v.init && (isCall(v.init) || v.init.type === "NewExpression")) {
            const framework = this.constructorOf(signs, v.init, file);
            if (framework) this.routers.set(moduleOf(file) + "." + v.id.name, framework);
          }
      else if (one.type === "ExpressionStatement" && one.expression.type === "AssignmentExpression" && one.expression.operator === "=" &&
               one.expression.left.type === "Identifier" && one.expression.right && (isCall(one.expression.right) || one.expression.right.type === "NewExpression")) {
        const framework = this.constructorOf(signs, one.expression.right, file);
        if (framework) this.routers.set(moduleOf(file) + "." + one.expression.left.name, framework);
      }
    }
  }

  constructorOf(signs, expr, file) {
    const callee = expr.callee;
    if (!callee) return null;
    if (callee.type === "Identifier") {
      const imp = signs.imports.get(file)?.get(callee.name);
      if (!imp) return null;
      if (imp.source === "express" && (imp.imported === "default" || imp.imported === "*")) return "express"; // express()
      if (imp.source === "express" && imp.imported === "Router") return "express"; // Router()
      if (imp.source === "fastify" && (imp.imported === "default" || imp.imported === "*" || imp.imported === "fastify" || imp.imported === "Fastify")) return "fastify";
      if ((imp.source === "koa-router" || imp.source === "@koa/router") && (imp.imported === "default" || imp.imported === "*" || imp.imported === "Router")) return "koa";
      if (imp.source === "hono" && imp.imported === "Hono") return "hono";
      return null;
    }
    if (isMember(callee) && !callee.computed && keyName(callee.property) === "Router" && callee.object.type === "Identifier") {
      const imp = signs.imports.get(file)?.get(callee.object.name);
      if (imp && imp.source === "express" && (imp.imported === "default" || imp.imported === "*")) return "express"; // express.Router()
    }
    return null;
  }

  /** The framework of a router name: a local name, or one brought in from another file. */
  frameworkOf(signs, file, name) {
    const local = moduleOf(file) + "." + name;
    if (this.routers.has(local)) return this.routers.get(local);
    return this.routers.get(signs.resolveLocal(name, file));
  }

  /** router.get('/shops', handler), and router.route('/shops').get(handler): the receiver is resolved in join, when every file is read. */
  readRegistrations(signs, file) {
    const tree = signs.asts.get(file);
    if (!tree) return;
    walk(tree, node => {
      if (!isCall(node) || !isMember(node.callee) || node.callee.computed) return;
      if (!WAYS.has(keyName(node.callee.property))) return;
      const receiver = node.callee.object;
      if (receiver.type === "Identifier" && node.arguments.length >= 2 && IS_PATH(node.arguments[0]))
        this.registrations.push({ receiver: receiver.name, file, node });
      else if (isCall(receiver) && isMember(receiver.callee) && !receiver.callee.computed && keyName(receiver.callee.property) === "route" &&
               receiver.callee.object.type === "Identifier" && receiver.arguments.length && IS_PATH(receiver.arguments[0]) && node.arguments.length)
        this.registrations.push({ receiver: receiver.callee.object.name, file, node });
    });
  }

  /**
   * The handler of a registration is its last argument, and every function written right there;
   * a named one before the last only checks or prepares the request.
   * It may stand in a wrapper: asyncHandler(login). A handler of a library is no logic of the project.
   */
  push(signs, framework, node, file) {
    const last = node.arguments.at(-1);
    for (const one of node.arguments.slice(0, -1)) {
      let inner = one;
      while (isCall(inner)) inner = inner.arguments.at(-1);
      if (isFunction(inner)) this.handlers.push({ framework, part: signs.functionName(inner, file), file, line: lineOf(node) });
    }
    let arg = last;
    while (isCall(arg)) arg = arg.arguments.at(-1);
    if (isFunction(arg)) this.handlers.push({ framework, part: signs.functionName(arg, file), file, line: lineOf(node) });
    else if (arg && (arg.type === "Identifier" || isMember(arg))) {
      const root = rootName(arg);
      const brought = signs.imports.get(file)?.get(root);
      // in a wrapper stands a handler or mere options: passport.authenticate('local', options)
      const known = brought ? signs.paths.fileOf(file, brought.source) : arg === last || signs.decls.get(file)?.has(root);
      const part = root && known ? signs.resolveName(arg, file) : null;
      if (part) this.handlers.push({ framework, part, file, line: lineOf(node) });
    }
  }

  /** NestJS: route marks on the methods of a class marked @Controller, the import resolved. */
  readNest(signs, file) {
    for (const info of signs.classes.values()) {
      if (info.file !== file) continue;
      const controller = (info.node.decorators || []).some(d => {
        const mark = signs.decoratorImport(d, file);
        return mark && mark.source === "@nestjs/common" && mark.name === "Controller";
      });
      if (!controller) continue;
      for (const entry of info.methods.values()) {
        if (!entry.node || entry.name === "constructor") continue;
        const marked = (entry.node.decorators || []).some(d => {
          const mark = signs.decoratorImport(d, file);
          return mark && mark.source === "@nestjs/common" && NEST_WAYS.has(mark.name);
        });
        if (marked) this.handlers.push({ framework: "nestjs", part: info.full + "." + entry.name, file, line: lineOf(entry.node) });
      }
    }
  }

  /** GraphQL: root operations on a class marked @Resolver, the marks from the same module. */
  readGraphQL(signs, file) {
    for (const info of signs.classes.values()) {
      if (info.file !== file) continue;
      const resolver = (info.node.decorators || []).find(d => {
        const mark = signs.decoratorImport(d, file);
        return mark && mark.name === "Resolver" && GRAPHQL_MODULES[mark.source];
      });
      if (!resolver) continue;
      const source = signs.decoratorImport(resolver, file).source;
      for (const entry of info.methods.values()) {
        if (!entry.node || entry.name === "constructor") continue;
        const marked = (entry.node.decorators || []).some(d => {
          const mark = signs.decoratorImport(d, file);
          return mark && mark.source === source && GRAPHQL_WAYS.has(mark.name);
        });
        if (marked) this.handlers.push({ framework: GRAPHQL_MODULES[source], part: info.full + "." + entry.name, file, line: lineOf(entry.node) });
      }
    }
  }

  /** Next.js: exported GET, POST and kin in a route.ts under an app folder. */
  readNext(signs, file) {
    if (!/(^|\/)app\//.test(file) || !/(^|\/)route\.(?:js|jsx|mjs|cjs|ts|tsx)$/.test(file)) return;
    const tree = signs.asts.get(file);
    if (!tree) return;
    for (const stmt of tree.body) {
      if (stmt.type !== "ExportNamedDeclaration" || !stmt.declaration) continue;
      const one = stmt.declaration;
      if (one.type === "FunctionDeclaration" && one.id && NEXT_WAYS.has(one.id.name))
        this.handlers.push({ framework: "next", part: moduleOf(file) + "." + one.id.name, file, line: lineOf(one) });
      else if (one.type === "VariableDeclaration")
        for (const v of one.declarations)
          if (v.id && v.id.type === "Identifier" && NEXT_WAYS.has(v.id.name) && v.init && isFunction(v.init))
            this.handlers.push({ framework: "next", part: moduleOf(file) + "." + v.id.name, file, line: lineOf(v) });
    }
  }

  join(signs) {
    for (const { receiver, file, node } of this.registrations) {
      const framework = this.frameworkOf(signs, file, receiver);
      if (framework) this.push(signs, framework, node, file);
    }
    const byFramework = new Map(); // framework => [{part, file, line}]
    for (const one of this.handlers) {
      if (!byFramework.has(one.framework)) byFramework.set(one.framework, []);
      byFramework.get(one.framework).push(one);
    }
    for (const framework of [...byFramework.keys()].sort()) {
      const parts = [...new Set(byFramework.get(framework).map(one => one.part))];
      if (parts.length < 3) continue;
      const first = byFramework.get(framework).slice().sort((a, b) => a.file < b.file ? -1 : a.file > b.file ? 1 : a.line - b.line)[0];
      const owner = signs.ownerOf(first.file);
      if (owner) signs.addGroup(owner, "page_controller", framework, first.file, first.line, parts);
    }
  }
}

module.exports = PageControllerSign;
