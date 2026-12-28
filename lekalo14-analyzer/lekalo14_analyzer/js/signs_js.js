"use strict";
// How design patterns look in the words of JavaScript and TypeScript, the twin of signs_py.py.
// scan_js.js calls join(records, root, files): it reads the sources once more, proves the signs and adds `groups`.
const fs = require("fs"),
  path = require("path"),
  { parse } = require("./vendor/babel-parser/lib/index.js");

const SOURCE = /\.(?:js|jsx|mjs|cjs|ts|tsx)$/;

const lineOf = n => (n && n.loc && n.loc.start ? n.loc.start.line : 1);
const isNode = n => n && typeof n.type === "string";
const isFunction = n =>
  !!n &&
  /^(FunctionDeclaration|FunctionExpression|ArrowFunctionExpression|ObjectMethod|ClassMethod|ClassPrivateMethod)$/.test(n.type);
const isCall = n => !!n && (n.type === "CallExpression" || n.type === "OptionalCallExpression");
const isMember = n => !!n && (n.type === "MemberExpression" || n.type === "OptionalMemberExpression");

function children(n) {
  const out = [];
  for (const k of Object.keys(n)) {
    if (k === "loc" || k === "parent" || /Comments$|^errors$|^tokens$/.test(k)) continue;
    const v = n[k];
    if (Array.isArray(v)) out.push(...v.filter(isNode));
    else if (isNode(v)) out.push(v);
  }
  return out;
}
function walk(n, see) {
  if (!isNode(n) || see(n) === false) return;
  for (const c of children(n)) walk(c, see);
}
function keyName(k) {
  if (!k) return null;
  if (k.type === "Identifier") return k.name;
  if (k.type === "StringLiteral") return k.value;
  if (k.type === "NumericLiteral") return String(k.value);
  if (k.type === "PrivateName") return k.id.name;
  return null;
}
function propName(k) {
  if (!k) return null;
  return k.type === "PrivateName" ? "#" + k.id.name : keyName(k);
}
function lastName(n) {
  if (!n) return null;
  if (n.type === "Identifier") return n.name;
  if (isMember(n) && !n.computed) return keyName(n.property);
  return null;
}
function rootName(n) {
  while (isMember(n) || isCall(n)) n = isCall(n) ? n.callee : n.object;
  return n && n.type === "Identifier" ? n.name : n && n.type === "ThisExpression" ? "this" : null;
}

const parserOptions = file => ({
  sourceType: "unambiguous",
  allowReturnOutsideFunction: true,
  errorRecovery: false,
  plugins: [/\.tsx?$/.test(file) ? "typescript" : null, /\.ts$/.test(file) ? null : "jsx", "decorators-legacy"].filter(Boolean),
});

const moduleOf = rel => rel.replace(SOURCE, "").replace(/\./g, "_").split("/").join(".");

/** The file a relative import points to. */
function resolved(root, rel, source, files) {
  if (!source.startsWith(".")) return null;
  const base = path.posix.normalize(path.posix.join(path.posix.dirname(rel), source));
  for (const tail of ["", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", "/index.js", "/index.ts", "/index.jsx", "/index.tsx"])
    if (files.has(base + tail)) return base + tail;
  return null;
}

/** The module a call to require/import names, or null. */
function requiredSource(n) {
  if (!isCall(n)) return null;
  if (!((n.callee.type === "Identifier" && n.callee.name === "require") || n.callee.type === "Import")) return null;
  const arg = n.arguments[0];
  return arg && arg.type === "StringLiteral" ? arg.value : null;
}

/** Names a file brings in: local => {source, imported}, where imported is a name, "default" or "*". */
function importsOf(tree) {
  const out = new Map();
  walk(tree, n => {
    if (n.type === "ImportDeclaration") {
      const source = n.source.value;
      for (const s of n.specifiers || []) {
        if (s.type === "ImportSpecifier") out.set(s.local.name, { source, imported: s.imported.name });
        else if (s.type === "ImportDefaultSpecifier") out.set(s.local.name, { source, imported: "default" });
        else if (s.type === "ImportNamespaceSpecifier") out.set(s.local.name, { source, imported: "*" });
      }
    }
    if (n.type === "VariableDeclarator" && n.init) {
      let source = null,
        imported = "*";
      const direct = requiredSource(n.init);
      if (direct !== null) source = direct;
      else if (n.init.type === "AwaitExpression") source = requiredSource(n.init.argument);
      else if (isMember(n.init) && !n.init.computed) {
        const inner = n.init.object;
        const req = requiredSource(inner) ?? (inner.type === "AwaitExpression" ? requiredSource(inner.argument) : null);
        if (req !== null) {
          source = req;
          imported = keyName(n.init.property);
        }
      }
      if (source === null) return;
      if (n.id.type === "Identifier") out.set(n.id.name, { source, imported });
      else if (n.id.type === "ObjectPattern")
        for (const p of n.id.properties || [])
          if (p.type === "ObjectProperty" && p.value && p.value.type === "Identifier")
            out.set(p.value.name, { source, imported: keyName(p.key) });
    }
  });
  return out;
}

/** Top-level declarations of a file: local name => {full, kind, node}. */
function declarationsOf(tree, file, fallback) {
  const out = new Map();
  const put = (name, kind, node) => {
    if (name) out.set(name, { full: moduleOf(file) + "." + name, kind, node, name });
  };
  const stack = [...tree.body];
  while (stack.length) {
    let s = stack.pop();
    if ((s.type === "ExportNamedDeclaration" || s.type === "ExportDefaultDeclaration") && s.declaration) s = s.declaration;
    if (s.type === "TSModuleDeclaration" && s.body && s.body.type === "TSModuleBlock") { stack.push(...s.body.body); continue; }
    if (s.type === "TSModuleDeclaration" && s.body && s.body.type === "TSModuleDeclaration") { stack.push(s.body); continue; }
    if (s.type === "ClassDeclaration") put(s.id ? s.id.name : fallback, "class", s);
    else if (s.type === "FunctionDeclaration") put(s.id ? s.id.name : fallback, "function", s);
    else if (s.type === "TSInterfaceDeclaration") put(s.id.name, "interface", s);
    else if (s.type === "TSTypeAliasDeclaration") put(s.id.name, "type", s);
    else if (s.type === "VariableDeclaration") {
      for (const v of s.declarations) {
        if (v.id.type !== "Identifier" || !v.init) continue;
        if (v.init.type === "ClassExpression") put(v.id.name, "class", v.init);
        else if (isFunction(v.init)) put(v.id.name, "function", v.init);
      }
    } else if (s.type === "ExpressionStatement" && s.expression.type === "AssignmentExpression") {
      const right = s.expression.right;
      const left = s.expression.left;
      if (right && right.type === "ClassExpression") {
        const name = lastName(left) || fallback;
        put(name, "class", right);
      } else if (isFunction(right)) {
        const name = lastName(left) || fallback;
        put(name, "function", right);
      }
    }
  }
  return out;
}

function defaultExportName(tree, file) {
  const fallback = path.basename(file).replace(SOURCE, "");
  for (const s of tree.body) {
    if (s.type !== "ExportDefaultDeclaration") continue;
    const d = s.declaration;
    if (!d) return null;
    if ((d.type === "ClassDeclaration" || d.type === "FunctionDeclaration") && d.id) return d.id.name;
    if (d.type === "Identifier") return d.name;
    return fallback;
  }
  return null;
}

class Signs {
  constructor(records, root, files) {
    this.records = records;
    this.root = root;
    this.files = [...files];
    this.knownFiles = new Set(files);
    this.byName = new Map(records.map(r => [r.name, r]));
    this.byFile = new Map();
    for (const r of records) {
      if (!this.byFile.has(r.file)) this.byFile.set(r.file, []);
      this.byFile.get(r.file).push(r);
    }
    this.asts = new Map();
    this.imports = new Map();
    this.decls = new Map();
    this.classes = new Map(); // full name => info
    this.groups = []; // {kind, name, file, line, parts, owner}
    this.paths = this.readPaths();
    this.externalCache = new Map();
    this.read();
    this.signs = this.loadSigns();
    for (const file of this.asts.keys()) for (const sign of this.signs) sign.read(this, file);
  }

  /** The signs in signs/js, one file per pattern, taken in name order. */
  loadSigns() {
    const dir = path.join(__dirname, "..", "signs", "js");
    if (!fs.existsSync(dir)) return [];
    const out = [];
    for (const file of fs.readdirSync(dir).sort()) {
      if (!/\.js$/.test(file)) continue;
      const mod = require(path.join(dir, file));
      const sign = typeof mod === "function" ? new mod() : mod;
      if (sign && typeof sign.read === "function" && typeof sign.join === "function") out.push(sign);
    }
    return out;
  }

  readPaths() {
    const out = [];
    for (const name of ["tsconfig.json", "tsconfig.base.json"]) {
      const file = path.join(this.root, name);
      if (!fs.existsSync(file)) continue;
      try {
        const raw = fs.readFileSync(file, "utf8");
        let text = "";
        let inString = false;
        let quote = "";
        for (let i = 0; i < raw.length; i++) {
          const ch = raw[i];
          const next = raw[i + 1];
          if (inString) {
            text += ch;
            if (ch === "\\") { text += raw[++i] || ""; continue; }
            if (ch === quote) inString = false;
            continue;
          }
          if (ch === '"' || ch === "'") { inString = true; quote = ch; text += ch; continue; }
          if (ch === "/" && next === "/") { while (i < raw.length && raw[i] !== "\n") i++; text += "\n"; continue; }
          if (ch === "/" && next === "*") { i += 2; while (i < raw.length && !(raw[i] === "*" && raw[i + 1] === "/")) i++; i++; continue; }
          text += ch;
        }
        text = text.replace(/,(\s*[}\]])/g, "$1");
        const data = JSON.parse(text);
        const opts = data.compilerOptions || {};
        const base = (opts.baseUrl || ".").replace(/\\/g, "/");
        for (const [key, targets] of Object.entries(opts.paths || {}))
          for (const target of Array.isArray(targets) ? targets : [targets])
            out.push({ key, target: path.posix.normalize(path.posix.join(base, String(target))) });
      } catch (e) {}
    }
    return out;
  }

  resolveExternal(source, what) {
    if (!this.paths.length || what === "*") return null;
    const key = source + "|" + what;
    if (this.externalCache.has(key)) return this.externalCache.get(key);
    let best = null;
    for (const map of this.paths) {
      if (map.key === source) {
        if (!best || map.key.length > best.map.key.length) best = { map, rest: "" };
      } else if (map.key.endsWith("/*")) {
        const prefix = map.key.slice(0, -1);
        if (source.startsWith(prefix) && (!best || map.key.length > best.map.key.length))
          best = { map, rest: source.slice(prefix.length) };
      }
    }
    let found = null;
    if (best) {
      let target = best.map.target;
      if (best.rest) target = target.includes("*") ? target.replace("*", best.rest) : path.posix.join(target, best.rest);
      const candidates = [];
      for (const [file, decls] of this.decls)
        if (file === target || file.startsWith(target + "/"))
          for (const decl of decls.values()) if (decl.name === what) candidates.push({ full: decl.full, file });
      if (candidates.length === 1) found = candidates[0].full;
      else if (candidates.length > 1) {
        const norm = text => text.toLowerCase().replace(/[^a-z0-9]/g, "");
        const want = norm(what);
        const match = candidates.filter(one => norm(path.posix.basename(one.file)).includes(want));
        if (match.length === 1) found = match[0].full;
      }
    }
    this.externalCache.set(key, found);
    return found;
  }

  read() {
    for (const rel of this.files) {
      try {
        const tree = parse(fs.readFileSync(path.join(this.root, rel), "utf8"), parserOptions(rel)).program;
        walk(tree, n => {
          for (const c of children(n)) c.parent = n;
        });
        this.asts.set(rel, tree);
        this.imports.set(rel, importsOf(tree));
        this.decls.set(rel, declarationsOf(tree, rel, path.basename(rel).replace(SOURCE, "")));
      } catch (e) {
        // the reader already names a broken file; signs simply pass it by
      }
    }
    for (const [file, tree] of this.asts) {
      for (const [local, decl] of this.decls.get(file)) {
        if (decl.kind !== "class") continue;
        const record = this.byName.get(decl.full);
        if (!record || record.kind === "module") continue;
        this.classes.set(decl.full, this.classInfo(decl.node, local, file, record));
      }
    }
  }

  /** The full name of a class, interface or type brought in by a file, or the name itself when outside. */
  resolveName(node, file) {
    if (!node) return null;
    if (node.type === "TSAsExpression" || node.type === "TSTypeAssertion" || node.type === "TSNonNullExpression")
      return this.resolveName(node.expression, file);
    if (node.type === "Identifier") return this.resolveLocal(node.name, file);
    if (node.type === "MemberExpression" || node.type === "TSQualifiedName") {
      const left = node.type === "MemberExpression" ? node.object : node.left;
      const right = node.type === "MemberExpression" ? node.property : node.right;
      const name = keyName(right);
      if (!name) return null;
      if (left.type === "Identifier") {
        const imported = this.imports.get(file)?.get(left.name);
        if (imported) {
          const base = this.importTarget(file, imported.source, "*");
          return base ? base + "." + name : imported.source + "." + name;
        }
        const local = this.resolveLocal(left.name, file);
        if (local && local !== left.name) return local + "." + name;
      }
      const base = this.resolveName(left, file);
      return base ? base + "." + name : name;
    }
    return null;
  }

  resolveLocal(name, file) {
    const decl = this.decls.get(file)?.get(name);
    if (decl) return decl.full;
    const imported = this.imports.get(file)?.get(name);
    if (imported) return this.resolveImport(file, imported);
    return name;
  }

  resolveImport(file, imported) {
    const { source, imported: what } = imported;
    if (!source.startsWith(".")) {
      const local = this.resolveExternal(source, what);
      if (local) return local;
      return source.replace(/\./g, "_") + "." + (what === "*" ? "" : what);
    }
    const target = resolved(this.root, file, source, this.knownFiles);
    if (!target) return null;
    if (what === "*") return moduleOf(target);
    if (what === "default") {
      const tree = this.asts.get(target);
      const name = tree ? defaultExportName(tree, target) : null;
      if (!name) return null;
      const decl = this.decls.get(target)?.get(name);
      return decl ? decl.full : moduleOf(target) + "." + name;
    }
    const decl = this.decls.get(target)?.get(what);
    if (decl) return decl.full;
    return moduleOf(target) + "." + what;
  }

  /** The module of a relative source file, for namespace imports. */
  importTarget(file, source, what) {
    if (what !== "*" || !source.startsWith(".")) return null;
    const target = resolved(this.root, file, source, this.knownFiles);
    return target ? moduleOf(target) : null;
  }

  /** A type from an annotation: {name, list, element}. */
  typeOf(annotation, file) {
    if (!annotation) return { name: null, list: false, element: null };
    const node = annotation.type === "TSTypeAnnotation" ? annotation.typeAnnotation : annotation;
    if (!node) return { name: null, list: false, element: null };
    if (node.type === "TSArrayType") {
      const element = this.typeOf(node.elementType, file).name;
      return { name: null, list: true, element };
    }
    if (node.type === "TSTypeOperator") return this.typeOf(node.typeAnnotation, file);
    if (node.type === "TSParenthesizedType") return this.typeOf(node.typeAnnotation, file);
    if (node.type === "TSOptionalType") return this.typeOf(node.typeAnnotation, file);
    if (node.type === "TSUnionType") {
      const nonEmpty = node.types.filter(t => !["TSNullKeyword", "TSUndefinedKeyword", "TSVoidKeyword"].includes(t.type));
      return nonEmpty.length === 1 ? this.typeOf(nonEmpty[0], file) : { name: null, list: false, element: null, any: true };
    }
    if (node.type === "TSIntersectionType") {
      const first = node.types[0];
      return first ? this.typeOf(first, file) : { name: null, list: false, element: null };
    }
    if (node.type === "TSTypeReference") {
      const name = this.resolveName(node.typeName, file);
      const args = node.typeArguments ? node.typeArguments.params || [] : [];
      if (name && /^(Array|ReadonlyArray|Iterable|ReadonlyIterable|Set|ReadonlySet|Collection)$/.test(name.split(".").pop()) && args.length)
        return { name: null, list: true, element: this.typeOf(args[0], file).name };
      if (name && /^(Map|ReadonlyMap|Record|Dictionary)$/.test(name.split(".").pop()) && args.length) {
        const key = this.typeOf(args[0], file);
        const value = this.typeOf(args[1] || args[0], file);
        return { name: null, list: true, element: value.name, key: key.name, map: true };
      }
      return { name, list: false, element: null };
    }
    if (node.type === "TSFunctionType") return { name: null, list: false, element: null, any: true, func: true };
    if (node.type === "TSTypeLiteral") {
      for (const member of node.members || [])
        if (member.type === "TSIndexSignature" && member.typeAnnotation) {
          const value = this.typeOf(member.typeAnnotation, file);
          return { name: null, list: true, element: value.name, map: true };
        }
      return { name: null, list: false, element: null };
    }
    if (/^(TSAnyKeyword|TSUnknownKeyword|TSNeverKeyword|TSObjectKeyword|TSStringKeyword|TSNumberKeyword|TSBooleanKeyword|TSSymbolKeyword|TSVoidKeyword|TSNullKeyword|TSUndefinedKeyword|TSBigIntKeyword|TSThisType|TSLiteralType)$/.test(node.type))
      return { name: null, list: false, element: null, any: true };
    return { name: null, list: false, element: null };
  }

  /** The class info of one class node: heritage, methods, fields, the constructor. */
  classInfo(node, local, file, record) {
    const full = record.name;
    const info = {
      full,
      local,
      file,
      record,
      node,
      ext: [],
      impl: [],
      methods: new Map(),
      fields: new Map(),
      ctor: null,
      given: new Map(),
      set: new Map(),
      late: new Map(),
      created: new Map(),
      symbolMethods: [],
    };
    if (node.superClass) {
      const parent = this.resolveName(node.superClass, file);
      if (parent) info.ext.push(parent);
    }
    for (const one of node.implements || []) {
      const parent = this.resolveName(one.expression, file);
      if (parent) info.impl.push(parent);
    }
    for (const member of node.body.body) {
      if (member.type === "ClassMethod" || member.type === "ClassPrivateMethod") {
        const name = propName(member.key);
        if (member.kind === "constructor") {
          info.ctor = member;
          continue;
        }
        if (member.computed && member.key && member.key.type === "MemberExpression" && member.key.object.type === "Identifier" &&
            member.key.object.name === "Symbol" && /^(iterator|asyncIterator)$/.test(keyName(member.key.property) || "")) {
          info.symbolMethods.push({ name: keyName(member.key.property), node: member, static: !!member.static });
        }
        if (name) info.methods.set(name, { name, node: member, key: member.key, static: !!member.static, computed: !!member.computed });
      } else if (member.type === "ClassProperty" || member.type === "ClassPrivateProperty" || member.type === "ClassAccessorProperty") {
        const name = propName(member.key);
        const type = this.typeOf(member.typeAnnotation, file);
        if (name) info.fields.set(name, { name, node: member, type, static: !!member.static, value: member.value });
        if (name && isFunction(member.value)) {
          info.methods.set(name, { name, node: member.value, key: member.key, static: !!member.static, property: true });
        }
        if (member.computed && member.key && member.key.type === "MemberExpression" && member.key.object.type === "Identifier" &&
            member.key.object.name === "Symbol" && /^(iterator|asyncIterator)$/.test(keyName(member.key.property) || "") && isFunction(member.value)) {
          info.symbolMethods.push({ name: keyName(member.key.property), node: member.value, static: !!member.static });
        }
        if (name && member.value && member.value.type === "NewExpression") {
          const made = this.newType(member.value, file);
          if (made) info.created.set(name, made);
        }
      } else if (member.type === "TSDeclareMethod") {
        const name = propName(member.key);
        if (name) info.methods.set(name, { name, node: member, key: member.key, static: !!member.static, noBody: true });
      }
    }
    this.readConstructor(info);
    this.readAssignments(info);
    return info;
  }

  /** The class an expression creates with new, or null. */
  newType(node, file) {
    if (!node || node.type !== "NewExpression") return null;
    if (node.callee.type === "ThisExpression") return null;
    return this.resolveName(node.callee, file);
  }

  /** Constructor parameters, parameter properties and fields given to the constructor. */
  readConstructor(info) {
    const ctor = info.ctor;
    const params = new Map();
    const list = ctor ? ctor.params || [] : [];
    for (const raw of list) {
      let param = raw;
      let property = false;
      if (param.type === "TSParameterProperty") {
        property = true;
        param = param.parameter;
      }
      if (param.type === "AssignmentPattern") {
        const inner = this.paramInfo(param.left, info.file, property);
        if (inner.name) {
          if (!inner.type.name && param.right && param.right.type === "NewExpression") {
            const made = this.newType(param.right, info.file);
            if (made) inner.type = { name: made, list: false, element: null };
          }
          params.set(inner.name, inner);
          if (property) info.fields.set(inner.name, { name: inner.name, node: param, type: inner.type, static: false, value: null });
          if (property) info.given.set(inner.name, { type: inner.type, node: raw });
        }
        continue;
      }
      const one = this.paramInfo(param, info.file, property);
      if (!one.name) continue;
      params.set(one.name, one);
      if (property) {
        info.fields.set(one.name, { name: one.name, node: param, type: one.type, static: false, value: null });
        info.given.set(one.name, { type: one.type, node: raw });
      }
    }
    info.params = params;
    if (!ctor) return;
    const body = ctor.body;
    if (!body) return;
    walk(body, node => {
      if (node.type !== "AssignmentExpression" || node.operator !== "=") return;
      const field = this.thisField(node.left, info);
      if (!field) return;
      const right = node.right;
      let type = null;
      if (right.type === "Identifier" && params.has(right.name)) type = params.get(right.name).type;
      else if (right.type === "NewExpression") type = { name: this.newType(right, info.file), list: false, element: null };
      else if (right.type === "LogicalExpression" || right.type === "ConditionalExpression") {
        const made = right.type === "NewExpression" ? right : null;
        const candidates = [right.left, right.right, right.consequent, right.alternate].filter(Boolean);
        const paramOne = candidates.find(c => c.type === "Identifier" && params.has(c.name));
        const newOne = candidates.find(c => c.type === "NewExpression");
        if (paramOne) type = params.get(paramOne.name).type;
        if ((!type || !type.name) && newOne) type = { name: this.newType(newOne, info.file), list: false, element: null };
        void made;
      }
      if (right.type === "NewExpression") {
        const made = this.newType(right, info.file);
        if (made) info.created.set(field, made);
      }
      if (right.type === "Identifier" && params.has(right.name)) {
        const known = info.fields.get(field);
        const givenType = type && type.name ? type : known && known.type && known.type.name ? known.type : { name: null, list: false, element: null };
        info.given.set(field, { type: givenType, node });
      }
    });
  }

  paramInfo(param, file, property) {
    if (!param) return { name: null, type: { name: null, list: false, element: null } };
    if (param.type === "Identifier")
      return { name: param.name, type: this.typeOf(param.typeAnnotation, file), property };
    return { name: null, type: { name: null, list: false, element: null } };
  }

  /** this.field, or null. */
  thisField(node, info) {
    if (!node) return null;
    if (isMember(node) && node.object.type === "ThisExpression" && !node.computed) {
      const name = propName(node.property);
      return name && (info.fields.has(name) || info.given.has(name) || info.set.has(name) || info.late.has(name) || info.created.has(name)) ? name : name;
    }
    return null;
  }

  /** Assignments in methods: fields set from a parameter, or created when first needed. */
  readAssignments(info) {
    for (const method of info.methods.values()) {
      if (!method.node || method.noBody) continue;
      const body = method.node.body;
      if (!body) continue;
      const params = new Map();
      for (const raw of method.node.params || []) {
        const one = this.paramInfo(raw, info.file, false);
        if (one.name) params.set(one.name, one);
      }
      walk(body, node => {
        if (node.type !== "AssignmentExpression") return;
        const field = this.thisField(node.left, info);
        if (!field) return;
        const right = node.right;
        if (right.type === "Identifier" && params.has(right.name)) {
          if (!info.given.has(field)) {
            const declared = info.fields.get(field);
            const type = right.type && params.get(right.name).type.name ? params.get(right.name).type
              : declared && declared.type && declared.type.name ? declared.type
                : { name: null, list: false, element: null };
            info.set.set(field, { type, node, param: right.name });
          }
        } else if (right.type === "NewExpression" || ((node.operator === "??=" || node.operator === "||=") && right.type === "NewExpression")) {
          const made = this.newType(right, info.file);
          if (made && !info.given.has(field)) {
            const declared = info.fields.get(field);
            const type = declared && declared.type && declared.type.name ? declared.type : { name: made, list: false, element: null };
            info.late.set(field, { type, node });
          }
        } else if (right.type === "LogicalExpression" || right.type === "ConditionalExpression") {
          const newOne = [right.left, right.right, right.consequent, right.alternate].find(c => c && c.type === "NewExpression");
          if (newOne && !info.given.has(field)) {
            const made = this.newType(newOne, info.file);
            if (made) {
              const declared = info.fields.get(field);
              const type = declared && declared.type && declared.type.name ? declared.type : { name: made, list: false, element: null };
              info.late.set(field, { type, node });
            }
          }
        }
      });
    }
  }

  /** All parents of a class or interface, nearest first. */
  above(name) {
    const found = [];
    const queue = [name];
    while (queue.length) {
      const one = queue.pop();
      for (const parent of this.heritage(one)) {
        if (!found.includes(parent)) {
          found.push(parent);
          queue.push(parent);
        }
      }
    }
    return found;
  }

  heritage(name) {
    const info = this.classes.get(name);
    if (info) return [...info.ext, ...info.impl];
    for (const [file, decls] of this.decls) {
      for (const decl of decls.values()) {
        if (decl.full === name && decl.kind === "interface") {
          return (decl.node.extends || []).map(e => this.resolveName(e.expression, file)).filter(Boolean);
        }
      }
    }
    return [];
  }

  /** All classes below a type. */
  below(name) {
    if (!this._belowCache) this._belowCache = new Map();
    if (this._belowCache.has(name)) return this._belowCache.get(name);
    const found = [];
    const seen = new Set([name]);
    const queue = [name];
    while (queue.length) {
      const one = queue.pop();
      for (const info of this.classes.values()) {
        if (seen.has(info.full)) continue;
        if ([...info.ext, ...info.impl].includes(one)) {
          seen.add(info.full);
          queue.push(info.full);
          found.push(info.full);
        }
      }
    }
    this._belowCache.set(name, found);
    return found;
  }

  addGroup(ownerRecord, kind, name, file, line, parts) {
    if (!ownerRecord) return;
    ownerRecord.groups = ownerRecord.groups || [];
    // a part is a full name, or a [name, file] pair when the sign knows the file itself
    const seen = new Set();
    ownerRecord.groups.push({
      kind,
      name,
      file,
      line,
      parts: parts
        .filter(p => {
          const key = Array.isArray(p) ? p[0] + "\n" + p[1] : p;
          if (seen.has(key)) return false;
          seen.add(key);
          return true;
        })
        .sort((a, b) => {
          const x = String(Array.isArray(a) ? a[0] : a),
            y = String(Array.isArray(b) ? b[0] : b);
          return x < y ? -1 : x > y ? 1 : 0;
        }),
    });
  }

  ownerOf(file) {
    return (this.byFile.get(file) || [])[0] || null;
  }

  /** The declaration of a full name, and the file it stands in, or null. */
  declOf(full) {
    for (const [file, decls] of this.decls)
      for (const decl of decls.values()) if (decl.full === full) return { decl, file };
    return null;
  }

  /** Whether a type is a declaration of this project. */
  isProjectType(full) {
    return !!full && (this.classes.has(full) || !!this.declOf(full));
  }

  /** "interface", "abstract" or "class" for a type of this project, or null outside it. */
  contractKind(full) {
    const found = this.declOf(full);
    if (found) {
      if (found.decl.kind === "interface") return "interface";
      if (found.decl.kind === "class" && found.decl.node && found.decl.node.abstract) return "abstract";
      if (found.decl.kind === "class") return "class";
      return null;
    }
    const record = this.byName.get(full);
    if (record) return record.kind === "abstract" ? "abstract" : record.kind === "class" ? "class" : null;
    return null;
  }

  /** A method whose body is only a throw: the abstract form without the keyword. */
  onlyThrows(node) {
    return !!node && node.body && node.body.type === "BlockStatement" && node.body.body.length === 1 &&
      node.body.body[0].type === "ThrowStatement";
  }

  /** Whether a class method entry is abstract: a declaration, the keyword, or only a throw. */
  isAbstractEntry(entry) {
    if (!entry || !entry.node) return false;
    return entry.node.type === "TSDeclareMethod" || !!entry.node.abstract || this.onlyThrows(entry.node);
  }

  /** The abstract method names declared by one type itself, without its parents. */
  ownAbstractMethods(full) {
    const out = new Set();
    const found = this.declOf(full);
    if (found && found.decl.kind === "interface") return new Set(this.methodsOfType(full));
    const info = this.classes.get(full);
    if (info) for (const entry of info.methods.values()) if (this.isAbstractEntry(entry)) out.add(entry.name);
    return out;
  }

  /** The abstract method names of a type and, by default, of its parents too. */
  abstractMethods(full, inherited = true) {
    const out = new Set();
    const queue = [full, ...(inherited ? this.above(full) : [])];
    for (const one of queue) for (const name of this.ownAbstractMethods(one)) out.add(name);
    return out;
  }

  /** The contract methods of a type: all of an interface, the abstract ones of an abstract class, including parents. */
  contractOf(full) {
    const out = new Set();
    const seen = new Set();
    const queue = [full];
    while (queue.length) {
      const one = queue.pop();
      if (seen.has(one)) continue;
      seen.add(one);
      const kind = this.contractKind(one);
      if (kind === "interface") for (const name of this.methodsOfType(one)) out.add(name);
      else if (kind === "abstract" || kind === "class") {
        const abstract = this.ownAbstractMethods(one);
        if (abstract.size) for (const name of abstract) out.add(name);
        else if (kind === "abstract") for (const name of this.methodsOfType(one)) out.add(name);
      }
      for (const parent of this.heritage(one)) if (!seen.has(parent)) queue.push(parent);
    }
    return out;
  }

  /** A method's parameters: name => {node, type, hasDefault, rest}. */
  methodParams(node, file) {
    const out = new Map();
    for (const raw of node.params || []) {
      let param = raw, hasDefault = false, rest = false;
      if (param.type === "TSParameterProperty") param = param.parameter;
      if (param.type === "AssignmentPattern") { hasDefault = true; param = param.left; }
      if (param.type === "RestElement") { rest = true; param = param.argument; }
      if (param.type === "Identifier") out.set(param.name, { node: param, type: this.typeOf(param.typeAnnotation, file),
        annotation: param.typeAnnotation ? param.typeAnnotation.typeAnnotation.type : null, hasDefault, rest });
    }
    return out;
  }

  /** The field name of a `this.field` expression, or null. */
  thisFieldName(node) {
    if (!isMember(node) || node.computed || node.object.type !== "ThisExpression") return null;
    return propName(node.property);
  }

  /** The type of a field, from its declaration or from what was given to it. */
  fieldTypeInfo(info, field) {
    const declared = info.fields.get(field);
    if (declared && declared.type && (declared.type.name || declared.type.list)) return declared.type;
    for (const map of [info.given, info.set, info.late]) {
      const entry = map.get(field);
      if (entry && entry.type && (entry.type.name || entry.type.list)) return entry.type;
    }
    if (info.created.has(field)) return { name: info.created.get(field), list: false, element: null };
    if (declared && declared.type) return declared.type;
    return { name: null, list: false, element: null };
  }

  /** A map-like field: {kind: "map" | "object", element, key} or null for lists and plain fields. */
  mapFieldInfo(info, field) {
    const declared = info.fields.get(field);
    if (declared && declared.type && declared.type.map) return { kind: "map", element: declared.type.element, key: declared.type.key ?? null };
    const type = this.fieldTypeInfo(info, field);
    if (type && type.map) return { kind: "map", element: type.element, key: type.key ?? null };
    if (type && type.list) return null;
    const initIsMap = node => node && node.type === "NewExpression" && node.callee.type === "Identifier" && node.callee.name === "Map";
    const initIsObject = node => node && (node.type === "ObjectExpression" ||
        (isCall(node) && isMember(node.callee) && !node.callee.computed && keyName(node.callee.property) === "create" &&
         node.callee.object && node.callee.object.type === "Identifier" && node.callee.object.name === "Object" &&
         node.arguments.length === 1 && node.arguments[0].type === "NullLiteral"));
    if (declared && declared.value) {
      if (initIsMap(declared.value)) return { kind: "map", element: null, key: null };
      if (initIsObject(declared.value)) return { kind: "object", element: null, key: null };
    }
    const scan = node => {
      let found = null;
      walk(node, n => {
        if (found) return;
        if (n.type === "AssignmentExpression" && n.operator === "=" && this.thisFieldName(n.left) === field) {
          if (initIsMap(n.right)) found = { kind: "map", element: null, key: null };
          else if (initIsObject(n.right)) found = { kind: "object", element: null, key: null };
        }
      });
      return found;
    };
    if (info.ctor && info.ctor.body) {
      const found = scan(info.ctor.body);
      if (found) return found;
    }
    for (const entry of info.methods.values()) {
      if (!entry.node || entry.noBody || !entry.node.body) continue;
      const found = scan(entry.node.body);
      if (found) return found;
    }
    return null;
  }

  /** The name a decorator calls and the source it was brought in from, or null when it is not an import. */
  decoratorImport(decorator, file) {
    let expr = decorator && decorator.expression;
    if (!expr) return null;
    if (expr.type === "CallExpression" || expr.type === "OptionalCallExpression") expr = expr.callee;
    if (expr.type === "Identifier") {
      const imp = this.imports.get(file)?.get(expr.name);
      return imp ? { name: imp.imported === "default" ? expr.name : imp.imported, source: imp.source } : null;
    }
    if (isMember(expr) && !expr.computed && expr.object.type === "Identifier") {
      const imp = this.imports.get(file)?.get(expr.object.name);
      if (imp && (imp.imported === "*" || imp.imported === "default")) return { name: keyName(expr.property), source: imp.source };
    }
    return null;
  }

  /** Whether a type was brought into a file by an import. */
  importedType(file, type) {
    if (!type) return false;
    for (const imported of (this.imports.get(file) || new Map()).values())
      if (this.resolveImport(file, imported) === type) return true;
    return false;
  }

  /** The type of a method's answer from its annotation, or null without one. */
  returnTypeOf(entry, file) {
    if (!entry || !entry.node || !entry.node.returnType) return null;
    return this.typeOf(entry.node.returnType, file);
  }

  /** The class a method's answer is declared to be, unwrapping a nullable union, or null. */
  returnClassName(entry, file) {
    if (!entry || !entry.node || !entry.node.returnType) return null;
    const node = entry.node.returnType.type === "TSTypeAnnotation" ? entry.node.returnType.typeAnnotation : entry.node.returnType;
    if (!node) return null;
    if (node.type === "TSTypeReference") return this.resolveName(node.typeName, file);
    if (node.type === "TSUnionType") {
      const refs = node.types.filter(t => t.type === "TSTypeReference");
      if (refs.length === 1 && node.types.every(t => t.type === "TSTypeReference" || ["TSNullKeyword", "TSUndefinedKeyword", "TSVoidKeyword"].includes(t.type)))
        return this.resolveName(refs[0].typeName, file);
    }
    return null;
  }

  /** Whether a method's declared answer is plain data: a primitive, a null, or an array of them. */
  plainReturnType(entry, file) {
    if (!entry || !entry.node || !entry.node.returnType) return false;
    const node = entry.node.returnType.type === "TSTypeAnnotation" ? entry.node.returnType.typeAnnotation : entry.node.returnType;
    if (!node) return false;
    const primitive = t => /^(TSStringKeyword|TSNumberKeyword|TSBooleanKeyword|TSBigIntKeyword|TSSymbolKeyword|TSNullKeyword|TSUndefinedKeyword|TSVoidKeyword)$/.test(t.type);
    if (primitive(node)) return true;
    if (node.type === "TSArrayType") return this.plainReturnType({ node: { returnType: { type: "TSTypeAnnotation", typeAnnotation: node.elementType } } }, file);
    if (node.type === "TSUnionType") return node.types.length > 0 && node.types.every(primitive);
    return false;
  }

  /** Whether a type name is a plain value: string, number, boolean and their kin. */
  isPlainName(name) {
    if (!name) return false;
    const short = name.split(".").pop().toLowerCase();
    return /^(string|number|boolean|symbol|bigint|void|undefined|null|any|unknown|never|object|date|error)$/.test(short);
  }

  /** Whether a type name can hold an object or a function, not plain data. */
  isObjectName(name) {
    return !!name && !this.isPlainName(name);
  }

  /** The statements of a method's own body, without nested functions. */
  ownStatements(entry) {
    if (!entry || !entry.node || !entry.node.body || entry.node.body.type !== "BlockStatement") return [];
    const out = [];
    const visit = node => {
      if (!isNode(node)) return;
      if (node !== entry.node.body && isFunction(node)) return;
      if (node.type === "ReturnStatement") out.push(node);
      for (const c of children(node)) visit(c);
    };
    visit(entry.node.body);
    return out;
  }

  join() {
    this.singletons();
    this.iterators();
    this.strategies();
    this.observers();
    this.providers();
    this.modules();
    this.composites();
    this.wrappers();
    this.visitors();
    this.pipes();
    this.factories();
    this.states();
    for (const sign of this.signs || []) sign.join(this);
  }

  singletons() {
    for (const info of this.classes.values()) {
      const made = [];
      walk(info.node, n => {
        if (n.type === "NewExpression" && this.createsClass(n, info)) made.push(n);
      });
      if (made.length !== 1) continue;
      let place = null;
      for (const method of info.methods.values()) {
        if (!method.static || !method.node || method.noBody) continue;
        const body = method.node.body;
        if (!body) continue;
        const node = body.type === "BlockStatement" ? body : null;
        const steps = node ? node.body : [];
        let keeps = null;
        walk(body, n => {
          if (keeps) return;
          if (n.type === "AssignmentExpression") {
            const field = this.staticField(n.left, info);
            if (!field) return;
            const right = n.right;
            const creates = right.type === "NewExpression" && this.createsClass(right, info)
              || right.type === "LogicalExpression" && [right.left, right.right].some(c => c.type === "NewExpression" && this.createsClass(c, info));
            if (!creates) return;
            if (this.whenEmpty(n, field, info)) keeps = n;
          }
        });
        if (!keeps) {
          // return Class.field ??= new Class()
          walk(body, n => {
            if (keeps) return;
            if (n.type === "AssignmentExpression" && (n.operator === "??=" || n.operator === "||=")) {
              const field = this.staticField(n.left, info);
              if (field && n.right.type === "NewExpression" && this.createsClass(n.right, info)) keeps = n;
            } else if (n.type === "LogicalExpression" && (n.operator === "??" || n.operator === "||")) {
              const left = n.left;
              if (left.type === "AssignmentExpression" && this.staticField(left.left, info) && left.right.type === "NewExpression" &&
                  this.createsClass(left.right, info)) keeps = left;
              else if (n.right.type === "AssignmentExpression" && this.staticField(n.right.left, info) && n.right.right.type === "NewExpression" &&
                       this.createsClass(n.right.right, info)) keeps = n.right;
            }
          });
        }
        if (!keeps) continue;
        const returns = [];
        walk(body, n => {
          if (n.type === "ReturnStatement" && n.argument) returns.push(n.argument);
          if (n.type === "ArrowFunctionExpression") returns.push(n.body);
        });
        const returnsField = returns.some(r => {
          const f = this.staticField(r, info);
          if (f) return true;
          if (r.type === "AssignmentExpression" && (r.operator === "??=" || r.operator === "||=") && this.staticField(r.left, info)) return true;
          if (r.type === "LogicalExpression") return [r.left, r.right].some(c => this.staticField(c, info) || (c.type === "AssignmentExpression" && this.staticField(c.left, info)));
          return false;
        });
        if (!returnsField) continue;
        const newOne = [];
        walk(keeps, n => {
          if (n.type === "NewExpression" && this.createsClass(n, info)) newOne.push(n);
        });
        if (newOne.length) place = newOne[0];
      }
      if (!place) continue;
      this.addGroup(info.record, "singleton", info.full, info.record.file, lineOf(place), [info.full]);
    }
  }

  iterators() {
    for (const info of this.classes.values()) {
      for (const one of info.symbolMethods) {
        if (one.static || !one.node) continue;
        const body = one.node.body;
        if (!body) continue;
        let own = false;
        walk(body, n => {
          if (own) return false;
          if (isMember(n) && n.object.type === "ThisExpression" && propName(n.property)) own = true;
        });
        if (!own) continue;
        this.addGroup(info.record, "iterator", info.full, info.record.file, lineOf(one.node), [info.full]);
        break;
      }
    }
  }


  /** Known functions and classes of the project: full names a table may hold. */
  knownParts() {
    const out = new Set();
    for (const r of this.records) {
      if (r.kind === "module") {
        for (const name of Object.keys(r.methods || {})) if (name !== "top level") out.add(r.name + "." + name);
      } else out.add(r.name);
    }
    return out;
  }

  /** The full name of a table part, when it is a function or class of the project. */
  partName(node, file, known) {
    if (!node) return null;
    if (node.type === "TSAsExpression" || node.type === "TSTypeAssertion") return this.partName(node.expression, file, known);
    if (node.type === "Identifier" || isMember(node) || node.type === "TSQualifiedName") {
      const name = this.resolveName(node, file);
      return name && known.has(name) ? name : null;
    }
    return null;
  }

  /** The name a function goes by where it is written: its own, its variable, its property, or anon<line>. */
  scopeLabel(fn) {
    if (fn.id && fn.id.name) return fn.id.name;
    let node = fn, parent = fn.parent;
    while (parent && parent.type === "CallExpression" && (parent.callee === node || parent.arguments.includes(node))) { node = parent; parent = parent.parent; } // an IIFE or a wrapped callback is named by what it is assigned to
    if (parent) {
      if (parent.type === "VariableDeclarator" && parent.id && parent.id.type === "Identifier") return parent.id.name;
      if (parent.type === "AssignmentExpression") {
        const name = lastName(parent.left);
        if (name) return name;
      }
      if (parent.type === "ObjectProperty" || parent.type === "ObjectMethod") {
        const name = keyName(parent.key);
        if (name) return name;
      }
      if (parent.type === "ClassProperty" || parent.type === "ClassMethod" || parent.type === "ClassPrivateMethod") {
        const name = propName(parent.key);
        if (name) return name;
      }
    }
    return "anon" + lineOf(fn);
  }

  /** module + the chain of enclosing functions (including scopeNode itself) + name. Program scopes have no chain. */
  qualifiedForScope(scopeNode, name, file) {
    const module = moduleOf(file);
    if (!scopeNode || scopeNode.type === "Program") return module + "." + name;
    const chain = [];
    let cur = scopeNode;
    while (cur) {
      if (isFunction(cur)) chain.unshift(this.scopeLabel(cur));
      cur = cur.parent;
    }
    return module + (chain.length ? "." + chain.join(".") : "") + "." + name;
  }

  /** Direct bindings of one scope: name => {kind} for function, class, import or other. Nested functions keep their own. */
  bindingsFor(scopeNode) {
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
  partNameScoped(node, file, known, stack) {
    if (!node) return null;
    if (node.type === "TSAsExpression" || node.type === "TSTypeAssertion" || node.type === "TSSatisfiesExpression")
      return this.partNameScoped(node.expression, file, known, stack);
    if (node.type === "Identifier" && stack) {
      for (let i = stack.length - 1; i >= 0; i--) {
        const binding = stack[i].bindings.get(node.name);
        if (!binding) continue;
        if (binding.kind === "function" || binding.kind === "class") return this.qualifiedForScope(stack[i].scopeNode, node.name, file);
        if (binding.kind === "import") break;
        return null; // a nearer binding that is no function hides the outer one
      }
    }
    return this.partName(node, file, known);
  }

  /** Tables of three or more functions or classes: at module level and in the body of a function, one per scope. */
  tables() {
    const known = this.knownParts();
    const out = [];
    for (const [file, tree] of this.asts) {
      const stack = []; // frames {scopeNode, bindings, open: Map name => table}
      const lookupOpen = name => {
        for (let i = stack.length - 1; i >= 0; i--)
          if (stack[i].bindings.has(name)) return stack[i].open.get(name) || null;
        return null;
      };
      const visit = node => {
        if (!isNode(node)) return;
        if (node.type === "Program" || isFunction(node)) {
          stack.push({ scopeNode: node, bindings: this.bindingsFor(node), open: new Map() });
          for (const c of children(node)) visit(c);
          stack.pop();
          return;
        }
        if (node.type === "VariableDeclaration") {
          for (const v of node.declarations) {
            if (!v.id || v.id.type !== "Identifier" || !v.init) continue;
            const name = this.qualifiedForScope(stack[stack.length - 1].scopeNode, v.id.name, file);
            const parts = this.tableParts(v.init, file, known, stack);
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
              const part = this.partNameScoped(expr.right, file, known, stack);
              if (part) one.parts.push(part);
            }
          } else if (isCall(expr) && isMember(expr.callee) && !expr.callee.computed &&
                     keyName(expr.callee.property) === "set" && expr.callee.object.type === "Identifier" && expr.arguments.length >= 2) {
            const one = lookupOpen(expr.callee.object.name);
            if (one && one.kind === "map") {
              const part = this.partNameScoped(expr.arguments[1], file, known, stack);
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

  tableParts(init, file, known, stack) {
    if (!init) return null;
    while (init && (init.type === "TSAsExpression" || init.type === "TSSatisfiesExpression" ||
                    init.type === "TSNonNullExpression" || init.type === "ParenthesizedExpression")) init = init.expression;
    if (!init) return null;
    if (init.type === "CallExpression" && isMember(init.callee) && !init.callee.computed &&
        keyName(init.callee.property) === "freeze" && init.callee.object.type === "Identifier" &&
        init.callee.object.name === "Object" && init.arguments.length)
      return this.tableParts(init.arguments[0], file, known, stack);
    if (init.type === "ObjectExpression") {
      if (init.properties.length < 3) return null;
      const parts = [];
      for (const p of init.properties) {
        if (p.type !== "ObjectProperty") return null;
        const one = this.partNameScoped(p.value, file, known, stack);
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
        const one = this.partNameScoped(entry.elements[1], file, known, stack);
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
  tableName(node, file, tables, callNode) {
    while (node && (node.type === "TSAsExpression" || node.type === "TSSatisfiesExpression" ||
                    node.type === "TSNonNullExpression" || node.type === "ParenthesizedExpression")) node = node.expression;
    if (!node) return null;
    if (node.type === "Identifier" && callNode) {
      let cur = callNode.parent;
      while (cur) {
        if (isFunction(cur) || cur.type === "Program") {
          const bindings = this.bindingsFor(cur);
          if (bindings.has(node.name)) {
            const one = tables.find(t => t.varName === node.name && t.scopeNode === cur);
            return one || null; // a nearer binding, table or not, hides the outer one
          }
        }
        cur = cur.parent;
      }
    }
    const name = this.resolveName(node, file);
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
  takenFrom(node, file, tables, callNode) {
    while (node && (node.type === "TSAsExpression" || node.type === "TSSatisfiesExpression" ||
                    node.type === "TSNonNullExpression" || node.type === "ParenthesizedExpression")) node = node.expression;
    if (!node) return null;
    if (isMember(node) && node.computed) {
      if (!this.dynamicKey(node.property)) return null;
      return this.tableName(node.object, file, tables, callNode);
    }
    if (isCall(node) && isMember(node.callee) && !node.callee.computed && keyName(node.callee.property) === "get" && node.arguments.length) {
      if (!this.dynamicKey(node.arguments[0])) return null;
      return this.tableName(node.callee.object, file, tables, callNode);
    }
    return null;
  }

  strategies() {
    const tables = this.tables();
    if (!tables.length) return;
    const found = new Map();
    for (const [file, tree] of this.asts) {
      walk(tree, node => {
        if (node.type === "CallExpression" || node.type === "OptionalCallExpression" || node.type === "NewExpression") {
          const table = this.takenFrom(node.callee, file, tables, node);
          if (table && !found.has(table)) found.set(table, { file, line: lineOf(node) });
        }
      });
    }
    for (const [table, where] of found) {
      this.addGroup(this.ownerOf(where.file), "strategy", table.name, where.file, where.line, table.parts);
    }
  }


  /** The full name of a function wherever it is written: module, class, enclosing functions, then its own label. */
  functionName(fn, file) {
    if (fn.type === "ClassMethod" || fn.type === "ClassPrivateMethod") {
      let cur = fn.parent;
      while (cur && cur.type !== "ClassDeclaration" && cur.type !== "ClassExpression") cur = cur.parent;
      const key = propName(fn.key);
      if (cur && cur.id && key) return moduleOf(file) + "." + cur.id.name + "." + key;
    }
    const chain = [];
    let cur = fn.parent;
    while (cur) {
      if (isFunction(cur)) chain.unshift(this.scopeLabel(cur));
      cur = cur.parent;
    }
    return moduleOf(file) + (chain.length ? "." + chain.join(".") : "") + "." + this.scopeLabel(fn);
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

  /** Visit a function's own body, never going into a nested function. */
  ownWalk(fn, see) {
    if (!fn.body) return;
    const visit = node => {
      if (!isNode(node)) return;
      if (node !== fn.body && isFunction(node)) return;
      see(node);
      for (const c of children(node)) visit(c);
    };
    visit(fn.body);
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
  localFunctionNames(fn) {
    const out = new Set();
    this.ownWalk(fn, node => {
      if (node.type === "FunctionDeclaration" && node.id) out.add(node.id.name);
      else if (node.type === "VariableDeclarator" && node.id && node.id.type === "Identifier" && node.init && isFunction(node.init)) out.add(node.id.name);
    });
    return out;
  }

  /** The function a local name stands for in a function, or null. */
  findLocalFunction(fn, name) {
    let found = null;
    this.ownWalk(fn, node => {
      if (found) return;
      if (node.type === "FunctionDeclaration" && node.id && node.id.name === name) found = node;
      else if (node.type === "VariableDeclarator" && node.id && node.id.type === "Identifier" && node.id.name === name && node.init && isFunction(node.init)) found = node.init;
    });
    return found;
  }

  /** Aliases taken from a holder in a function and in the functions around it, innermost first. */
  observerContext(fn) {
    const aliases = new Map();
    const chain = [fn];
    let cur = fn.parent;
    while (cur) {
      if (isFunction(cur)) chain.push(cur);
      cur = cur.parent;
    }
    for (const scopeFn of chain)
      this.ownWalk(scopeFn, node => {
        if (node.type === "VariableDeclarator" && node.id && node.id.type === "Identifier" && node.init && !aliases.has(node.id.name)) aliases.set(node.id.name, node.init);
        else if (node.type === "AssignmentExpression" && node.operator === "=" && node.left && node.left.type === "Identifier" && !aliases.has(node.left.name))
          aliases.set(node.left.name, node.right);
      });
    return { aliases, params: this.paramNames(fn), localFuncs: this.localFunctionNames(fn) };
  }

  /** The holder an expression goes through: the holder itself, an alias, .get(key), holder[key], Array.from(...) or [...x]. */
  resolveHolderSource(node, holders, ctx, seen = new Set()) {
    while (node && (node.type === "TSAsExpression" || node.type === "TSSatisfiesExpression" || node.type === "TSNonNullExpression" || node.type === "ParenthesizedExpression"))
      node = node.expression;
    if (!node) return null;
    if (node.type === "Identifier") {
      if (ctx.aliases.has(node.name) && !seen.has(node.name)) {
        seen.add(node.name);
        const through = this.resolveHolderSource(ctx.aliases.get(node.name), holders, ctx, seen);
        if (through) return through;
      }
      if (ctx.params.has(node.name)) return null;
      return holders.find(h => h.varName === node.name && !h.classInfo) || null;
    }
    if (isMember(node) && node.object.type === "ThisExpression" && !node.computed) {
      const name = propName(node.property);
      return holders.find(h => h.classInfo && h.varName === name) || null;
    }
    if (isMember(node) && node.computed) return this.resolveHolderSource(node.object, holders, ctx, seen);
    if (isCall(node) && isMember(node.callee) && !node.callee.computed) {
      const method = keyName(node.callee.property);
      if (method === "get" || method === "values") return this.resolveHolderSource(node.callee.object, holders, ctx, seen);
      if (method === "from" && node.callee.object.type === "Identifier" && node.callee.object.name === "Array" && node.arguments.length)
        return this.resolveHolderSource(node.arguments[0], holders, ctx, seen);
    }
    if (node.type === "ArrayExpression") {
      const spread = (node.elements || []).find(e => e && e.type === "SpreadElement");
      if (spread) return this.resolveHolderSource(spread.argument, holders, ctx, seen);
    }
    return null;
  }

  isFunctionArg(node, ctx) {
    if (isFunction(node)) return true;
    if (node && node.type === "Identifier") return ctx.params.has(node.name) || ctx.localFuncs.has(node.name);
    return false;
  }

  /** A function that puts a function or an object of its own into the holder. */
  isSubscribe(fn, holder, holders) {
    const ctx = this.observerContext(fn);
    let found = null;
    this.ownWalk(fn, node => {
      if (found || !isCall(node) || !isMember(node.callee) || node.callee.computed) return;
      const method = keyName(node.callee.property);
      let arg = null;
      if ((method === "add" || method === "push") && node.arguments.length >= 1) arg = node.arguments[0];
      else if (method === "set" && node.arguments.length >= 2) arg = node.arguments[1];
      if (arg && this.resolveHolderSource(node.callee.object, holders, ctx) === holder &&
          (isFunction(arg) || (arg.type === "Identifier" && (ctx.params.has(arg.name) || ctx.localFuncs.has(arg.name)))))
        found = { node, functionArg: this.isFunctionArg(arg, ctx), paramArg: arg.type === "Identifier" && ctx.params.has(arg.name) };
    });
    return found;
  }

  /** A body that calls a loop variable for every element, without handing the result on or taking elements out. */
  notifyBody(body, loopVar, holder, holders, ctx) {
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
            this.resolveHolderSource(node.callee.object, holders, ctx) === holder) takesOut = true;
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
  isNotify(fn, holder, holders) {
    const ctx = this.observerContext(fn);
    let found = null;
    this.ownWalk(fn, node => {
      if (found) return;
      if (node.type === "ForOfStatement") {
        if (this.resolveHolderSource(node.right, holders, ctx) !== holder) return;
        let loopVar = null;
        if (node.left.type === "VariableDeclaration" && node.left.declarations.length === 1 && node.left.declarations[0].id.type === "Identifier")
          loopVar = node.left.declarations[0].id.name;
        else if (node.left.type === "Identifier") loopVar = node.left.name;
        const info = loopVar && this.notifyBody(node.body, loopVar, holder, holders, ctx);
        if (info) found = { node, ...info };
        return;
      }
      if (isCall(node) && isMember(node.callee) && !node.callee.computed && keyName(node.callee.property) === "forEach" && node.arguments.length) {
        if (this.resolveHolderSource(node.callee.object, holders, ctx) !== holder) return;
        let callback = node.arguments[0];
        if (!isFunction(callback) && callback.type === "Identifier") callback = this.findLocalFunction(fn, callback.name);
        if (!callback || !isFunction(callback)) return;
        const first = callback.params && callback.params[0];
        if (!first || first.type !== "Identifier") return;
        const info = this.notifyBody(callback.body, first.name, holder, holders, ctx);
        if (info) found = { node, ...info };
      }
    });
    return found;
  }

  /** Whether a function empties the holder: clear(), length = 0, or writing back an empty array. */
  holderEmptied(fn, holder, holders) {
    const ctx = this.observerContext(fn);
    let emptied = false;
    walk(fn, node => {
      if (emptied) return;
      if (isCall(node) && isMember(node.callee) && !node.callee.computed && keyName(node.callee.property) === "clear" &&
          this.resolveHolderSource(node.callee.object, holders, ctx) === holder) emptied = true;
      if (node.type === "AssignmentExpression" && node.operator === "=") {
        if (isMember(node.left) && !node.left.computed && keyName(node.left.property) === "length" && node.right.type === "NumericLiteral" && node.right.value === 0 &&
            this.resolveHolderSource(node.left.object, holders, ctx) === holder) emptied = true;
        if (node.right.type === "ArrayExpression" && !node.right.elements.length && this.resolveHolderSource(node.left, holders, ctx) === holder) emptied = true;
      }
    });
    return emptied;
  }

  /** A function that takes one subscriber out of the holder: delete by the function or by a Map key, splice by indexOf, or a filter written back. */
  isUnsubscribe(fn, holder, holders) {
    const ctx = this.observerContext(fn);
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
    this.ownWalk(fn, node => {
      if (found) return;
      if (isCall(node) && isMember(node.callee) && !node.callee.computed) {
        const method = keyName(node.callee.property);
        if (method === "delete" && node.arguments.length === 1 && node.arguments[0].type === "Identifier" &&
            this.resolveHolderSource(node.callee.object, holders, ctx) === holder) found = true;
        if (method === "splice" && node.arguments.length >= 2 && node.arguments[1].type === "NumericLiteral" && node.arguments[1].value === 1 &&
            isCall(node.arguments[0]) && isMember(node.arguments[0].callee) && !node.arguments[0].callee.computed &&
            keyName(node.arguments[0].callee.property) === "indexOf" && node.arguments[0].arguments.length === 1 && node.arguments[0].arguments[0].type === "Identifier" &&
            this.resolveHolderSource(node.callee.object, holders, ctx) === holder && this.resolveHolderSource(node.arguments[0].callee.object, holders, ctx) === holder) found = true;
        return;
      }
      if (node.type === "AssignmentExpression" && node.operator === "=" && node.right && isCall(node.right) && isMember(node.right.callee) && !node.right.callee.computed &&
          keyName(node.right.callee.property) === "filter" && this.resolveHolderSource(node.right.callee.object, holders, ctx) === holder &&
          this.resolveHolderSource(node.left, holders, ctx) === holder) {
        let callback = node.right.arguments[0];
        if (callback && !isFunction(callback) && callback.type === "Identifier") callback = this.findLocalFunction(fn, callback.name);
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

  /** Holders of functions: a Set, a Map, an empty array or an empty object, in module or function scope, and class fields. */
  observers() {
    for (const [file, tree] of this.asts) {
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
              holders.push({ name: this.qualifiedForScope(stack[stack.length - 1], v.id.name, file), varName: v.id.name, file, scopeNode: stack[stack.length - 1], kind: kindOf(v.init) });
        for (const c of children(node)) visit(c);
      };
      visit(tree);
      for (const info of this.classes.values()) {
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
      if (!holders.length) continue;
      const functions = [];
      walk(tree, n => { if (isFunction(n)) functions.push(n); });
      for (const holder of holders) {
        const subscribes = [], notifies = [], unsubs = [];
        for (const fn of functions) {
          if (!this.holderInScope(fn, holder)) continue;
          const sub = this.isSubscribe(fn, holder, holders);
          if (sub) subscribes.push({ fn, ...sub });
          const note = this.isNotify(fn, holder, holders);
          if (note) notifies.push({ fn, ...note, emptied: this.holderEmptied(fn, holder, holders) });
          if (this.isUnsubscribe(fn, holder, holders)) unsubs.push(fn);
        }
        // a subscriber can leave, or the notify passes an event and the holder is not emptied;
        // objects need a leaving subscriber, a function holder needs one of the two
        const proved = subscribes.some(s => notifies.some(n => n.fn !== s.fn &&
          ((n.direct && s.functionArg && (unsubs.length || (n.hasArg && !n.emptied))) ||
           (!n.direct && s.paramArg && unsubs.length && n.hasArg))));
        if (!proved) continue;
        const owner = this.ownerOf(file);
        if (!owner) continue;
        const parts = [...new Set([...subscribes, ...notifies].map(x => this.functionName(x.fn, file)))].map(n => [n, file]);
        this.addGroup(owner, "observer", holder.name, file, lineOf(notifies[0].node), parts);
        if (unsubs.length) {
          const group = owner.groups[owner.groups.length - 1];
          if (group && group.kind === "observer" && group.name === holder.name) group.unsubscribe = true;
        }
      }
    }
  }

  enclosingFunction(node) {
    let cur = node && node.parent;
    while (cur && !isFunction(cur)) cur = cur.parent;
    return cur;
  }

  /** The full name of a context identifier in a file, following its import. */
  contextKey(node, file) {
    if (!node || node.type !== "Identifier") return null;
    return this.contextKeyName(node.name, file);
  }

  contextKeyName(name, file) {
    const imported = this.imports.get(file)?.get(name);
    if (imported) return this.resolveImport(file, imported) || moduleOf(file) + "." + name;
    return moduleOf(file) + "." + name;
  }

  /** Whether a call name is a React hook brought in from react, as `useContext` or `React.useContext`. */
  isReactHook(callee, file, hook) {
    if (callee.type === "Identifier") {
      const imp = this.imports.get(file)?.get(callee.name);
      return !!imp && (imp.source === "react" || imp.source.endsWith("/react")) && imp.imported === hook;
    }
    if (isMember(callee) && !callee.computed && keyName(callee.property) === hook) {
      if (callee.object.type === "Identifier") {
        const imp = this.imports.get(file)?.get(callee.object.name);
        return !!imp && (imp.source === "react" || imp.source.endsWith("/react")) && (imp.imported === "default" || imp.imported === "*");
      }
      if (isCall(callee.object) && callee.object.callee.type === "Identifier" && callee.object.callee.name === "require" &&
          callee.object.arguments.length && callee.object.arguments[0].type === "StringLiteral" &&
          (callee.object.arguments[0].value === "react" || callee.object.arguments[0].value.endsWith("/react"))) return true;
    }
    return false;
  }

  isCreateContextCall(node, file) {
    return isCall(node) && (this.isReactHook(node.callee, file, "createContext"));
  }

  /** The constant string a node stands for: a literal, or a variable holding one in the same file. */
  constantString(node, file) {
    if (!node) return null;
    if (node.type === "StringLiteral") return node.value;
    if (node.type === "Identifier") {
      let found = null;
      const tree = this.asts.get(file);
      if (tree) walk(tree, n => {
        if (!found && n.type === "VariableDeclarator" && n.id && n.id.type === "Identifier" && n.id.name === node.name && n.init && n.init.type === "StringLiteral") found = n.init.value;
      });
      return found;
    }
    return null;
  }

  /** Contexts made by createContext, given out as a Provider and read elsewhere. Vue provide/inject with the same key is the same sign. */
  providers() {
    const contexts = new Map(); // full name => file it is made in
    for (const [file, tree] of this.asts) {
      walk(tree, node => {
        if (node.type === "VariableDeclarator" && node.id && node.id.type === "Identifier" && this.isCreateContextCall(node.init, file))
          contexts.set(moduleOf(file) + "." + node.id.name, file);
        else if (node.type === "AssignmentExpression" && node.operator === "=" && node.left && node.left.type === "Identifier" && this.isCreateContextCall(node.right, file))
          contexts.set(moduleOf(file) + "." + node.left.name, file);
      });
    }
    const found = new Map(); // key => {name, providers: [{fn, file, line}], readers: [{fn, file, line}]}
    const put = (key, name, role, node, file) => {
      if (!found.has(key)) found.set(key, { name, providers: [], readers: [] });
      const fn = this.enclosingFunction(node);
      if (!fn) return;
      const entry = { fn: this.functionName(fn, file), file, line: lineOf(node) };
      const list = role === "provider" ? found.get(key).providers : found.get(key).readers;
      if (!list.some(x => x.fn === entry.fn && x.file === entry.file)) list.push(entry);
    };
    for (const [file, tree] of this.asts) {
      walk(tree, node => {
        if (node.type === "JSXOpeningElement") {
          const name = node.name;
          const hasValue = node.attributes.some(a => a.type === "JSXAttribute" && a.name.name === "value");
          if (name.type === "JSXMemberExpression" && name.object.type === "JSXIdentifier") {
            const key = this.contextKeyName(name.object.name, file);
            if (!key || !contexts.has(key)) return;
            if (name.property.name === "Provider" && hasValue) put(key, key, "provider", node, file);
            else if (name.property.name === "Consumer") put(key, key, "reader", node, file);
          } else if (name.type === "JSXIdentifier") {
            const key = this.contextKeyName(name.name, file);
            if (key && contexts.has(key) && hasValue) put(key, key, "provider", node, file);
          }
          return;
        }
        if (!isCall(node)) return;
        if (this.isReactHook(node.callee, file, "useContext") || this.isReactHook(node.callee, file, "use")) {
          if (node.arguments.length && node.arguments[0].type === "Identifier") {
            const key = this.contextKey(node.arguments[0], file);
            if (key && contexts.has(key)) put(key, key, "reader", node, file);
          }
          return;
        }
        if (this.isReactHook(node.callee, file, "createElement") && node.arguments.length) {
          const first = node.arguments[0];
          if (isMember(first) && !first.computed && keyName(first.property) === "Provider" && first.object.type === "Identifier") {
            const key = this.contextKey(first.object, file);
            if (key && contexts.has(key)) {
              const props = node.arguments[1];
              if (!props || props.type !== "ObjectExpression" || props.properties.some(p => p.type === "ObjectProperty" && keyName(p.key) === "value")) put(key, key, "provider", node, file);
            }
          }
          return;
        }
        if (node.callee.type === "Identifier" && (node.callee.name === "provide" || node.callee.name === "inject") && node.arguments.length) {
          const key = this.constantString(node.arguments[0], file);
          if (key) put("vue:" + key, key, node.callee.name === "provide" ? "provider" : "reader", node, file);
        }
      });
    }
    for (const [key, entry] of found) {
      if (!entry.providers.length || !entry.readers.length) continue;
      if (!entry.providers.some(p => entry.readers.some(r => r.fn !== p.fn))) continue;
      const first = entry.providers[0];
      const owner = this.ownerOf(first.file);
      if (!owner) continue;
      const parts = [...new Set([...entry.providers, ...entry.readers].map(x => x.fn + "\n" + x.file))].map(s => s.split("\n"));
      const name = key.startsWith("vue:") ? moduleOf(first.file) + "." + key.slice(4) : key;
      this.addGroup(owner, "provider", name, first.file, first.line, parts);
    }
  }

  /** An immediately called function giving back an object of three or more inner functions, with something kept private. */
  modules() {
    for (const [file, tree] of this.asts) {
      walk(tree, node => {
        if (!isCall(node) || !isFunction(node.callee) || node.callee.params.length || node.arguments.length || !node.callee.body || node.callee.body.type !== "BlockStatement") return;
        // the result must be kept: a variable, an assignment, or an export
        let kept = null;
        const parent = node.parent;
        if (parent && parent.type === "VariableDeclarator" && parent.init === node && parent.id.type === "Identifier") kept = parent.id.name;
        else if (parent && parent.type === "AssignmentExpression" && parent.operator === "=" && parent.right === node) kept = lastName(parent.left);
        else if (parent && parent.type === "ExportDefaultDeclaration" && parent.declaration === node) kept = path.basename(file).replace(SOURCE, "");
        if (!kept) return;
        const declared = new Map(); // top-level name => node
        for (const stmt of node.callee.body.body) {
          if (stmt.type === "FunctionDeclaration" && stmt.id) declared.set(stmt.id.name, stmt);
          else if (stmt.type === "VariableDeclaration")
            for (const v of stmt.declarations) if (v.id && v.id.type === "Identifier") declared.set(v.id.name, v);
        }
        let returned = null;
        for (const stmt of node.callee.body.body)
          if (stmt.type === "ReturnStatement" && stmt.argument && stmt.argument.type === "ObjectExpression") returned = stmt.argument;
        if (!returned) return;
        const exported = [];
        for (const prop of returned.properties) {
          if (prop.type !== "ObjectProperty") continue;
          if (isFunction(prop.value)) exported.push(keyName(prop.key));
          else if (prop.value && prop.value.type === "Identifier" && declared.has(prop.value.name)) { const d = declared.get(prop.value.name); if (d.type === "FunctionDeclaration" || (d.type === "VariableDeclaration" || d.type === "VariableDeclarator") && isFunction(d.init || d)) exported.push(prop.value.name); }
        }
        if (exported.length < 3) return;
        if ([...declared.keys()].every(name => exported.includes(name))) return; // nothing is kept private
        const owner = this.ownerOf(file);
        if (!owner) return;
        const parts = [...new Set(exported.map(name => moduleOf(file) + "." + kept + "." + name))].map(n => [n, file]);
        this.addGroup(owner, "module", moduleOf(file) + "." + kept, file, lineOf(node), parts);
      });
    }
  }

  /** The method names a class or interface itself has. */
  methodsOfType(name) {
    const info = this.classes.get(name);
    if (info) return new Set([...info.methods.keys()].filter(m => m !== "constructor"));
    for (const [file, decls] of this.decls) {
      for (const decl of decls.values()) {
        if (decl.full !== name) continue;
        if (decl.kind === "interface") {
          const out = new Set();
          for (const m of decl.node.body?.body || []) {
            if (m.type === "TSMethodSignature") {
              const n = propName(m.key);
              if (n) out.add(n);
            } else if (m.type === "TSPropertySignature" && m.typeAnnotation?.typeAnnotation?.type === "TSFunctionType") {
              const n = propName(m.key);
              if (n) out.add(n);
            }
          }
          return out;
        }
      }
    }
    const record = this.byName.get(name);
    if (record && record.kind !== "module")
      return new Set(Object.keys(record.methods || {}).filter(m => !["constructor", "fields", "marks", "top level"].includes(m)));
    return new Set();
  }

  hasMethodInTree(name, method) {
    if (this.methodsOfType(name).has(method)) return true;
    return this.above(name).some(parent => this.methodsOfType(parent).has(method));
  }

  /** The own interface a wrapper extends or implements for a method; plain JS has no field type to read. */
  inferOwnInterface(info, method) {
    for (const candidate of [...info.ext, ...info.impl]) {
      if (this.hasMethodInTree(candidate, method)) return candidate;
    }
    return null;
  }

  /** The field type against the wrapper's own heritage: same type, or a common parent (a proxy). */
  matchType(info, typeName, method) {
    if (!typeName) return null;
    if (typeName === info.full) return { of_type: typeName, exact: true };
    const above = this.above(info.full);
    if (above.includes(typeName)) return { of_type: typeName, exact: true };
    const both = this.above(typeName).filter(parent => above.includes(parent) && this.methodsOfType(parent).has(method));
    if (both.length) return { of_type: both[0], exact: false };
    return null;
  }

  isKept(node) {
    if (!node) return false;
    if (node.type === "TSNonNullExpression" || node.type === "TSAsExpression") return this.isKept(node.expression);
    if (isMember(node) && node.computed) return this.isKept(node.object);
    if (isCall(node) && isMember(node.callee) && !node.callee.computed && keyName(node.callee.property) === "get") return this.isKept(node.callee.object);
    return isMember(node) && !node.computed && node.object.type === "ThisExpression";
  }

  mentionsHeld(node, field, info) {
    let found = false;
    walk(node, n => {
      if (found) return false;
      if (isMember(n) && n.object.type === "ThisExpression" && !n.computed && propName(n.property) === field) found = true;
    });
    return found;
  }

  aboutHeld(condition, field, info) {
    if (!this.mentionsHeld(condition, field, info)) return false;
    let nullish = false;
    walk(condition, n => {
      if (n.type === "NullLiteral" || (n.type === "Identifier" && n.name === "undefined")) nullish = true;
      if (n.type === "UnaryExpression" && n.operator === "!") nullish = true;
      if (n.type === "BinaryExpression" && /^(==|===|!=|!==)$/.test(n.operator)) nullish = true;
      if (n.type === "OptionalMemberExpression" || n.type === "OptionalCallExpression") nullish = true;
    });
    return nullish;
  }

  lastStatement(step) {
    if (!step) return null;
    if (step.type === "BlockStatement") return step.body[step.body.length - 1] || null;
    if (step.type === "IfStatement") return this.lastStatement(step.consequent);
    if (step.type === "ExpressionStatement" && step.expression && step.expression.type === "IfStatement") return this.lastStatement(step.expression);
    return step;
  }

  constant(node) {
    if (!node) return true;
    if (["StringLiteral", "NumericLiteral", "BooleanLiteral", "NullLiteral", "BigIntLiteral", "RegExpLiteral"].includes(node.type)) return true;
    if (node.type === "Identifier" && node.name === "undefined") return true;
    if (node.type === "TemplateLiteral" && node.expressions.length === 0) return true;
    return false;
  }

  refuses(step) {
    const last = this.lastStatement(step);
    if (!last) return false;
    if (last.type === "ThrowStatement") return true;
    if (last.type !== "ReturnStatement") return false;
    const value = last.argument;
    return !value || this.constant(value) || this.isKept(value);
  }

  /** What a method does with the call to the object it holds. */
  wayOf(body, call, field, info, method) {
    const callName = keyName(call.callee.property);
    const steps = body ? (body.type === "BlockStatement" ? body.body : [body]) : [];
    const holds = node => {
      let found = false;
      if (!node) return false;
      walk(node, n => {
        if (found) return false;
        if (n === call) found = true;
      });
      return found;
    };
    const passes = nodes => {
      let found = false;
      for (const node of nodes) {
        if (!node) continue;
        walk(node, n => {
          if (found) return false;
          if (isCall(n) && isMember(n.callee) && keyName(n.callee.property) === callName) found = true;
        });
      }
      return found;
    };
    const optional = () => (info.set.has(field) ? "chain_of_responsibility" : "decorator");
    // return this.kept[x] ??= this.inner.send(x), or the same as a logical expression
    let coalesced = null;
    walk(body, n => {
      if (coalesced) return false;
      if (n.type === "AssignmentExpression" && (n.operator === "??=" || n.operator === "||=") && this.isKept(n.left) && holds(n.right))
        coalesced = "proxy";
      if (n.type === "LogicalExpression" && (n.operator === "??" || n.operator === "||")) {
        const left = n.left;
        if (this.isKept(left) && holds(n.right)) coalesced = "proxy";
        if (left.type === "AssignmentExpression" && (left.operator === "??=" || left.operator === "||=") && this.isKept(left.left) && holds(left.right))
          coalesced = "proxy";
        if (n.right.type === "AssignmentExpression" && (n.right.operator === "??=" || n.right.operator === "||=") &&
            this.isKept(n.right.left) && holds(n.right.right)) coalesced = "proxy";
      }
      if (n.type === "ConditionalExpression" && this.isKept(n.consequent) && holds(n.alternate)) coalesced = "proxy";
      if (n.type === "ConditionalExpression" && this.isKept(n.alternate) && holds(n.consequent)) coalesced = "proxy";
    });
    if (coalesced) return coalesced;
    for (let i = 0; i < steps.length; i++) {
      const step = steps[i];
      if (step.type === "IfStatement") {
        const condition = step.test;
        const then = step.consequent;
        const other = step.alternate;
        if (holds(then) || holds(other)) {
          const here = holds(then) ? then : other;
          const rest = holds(then) ? (other ? [other] : steps.slice(i + 1)) : [then];
          if (this.aboutHeld(condition, field, info) && !this.assignsField(here, field, info)) return optional();
          let keeps = false;
          walk(here, n => {
            if (n.type === "AssignmentExpression" && this.isKept(n.left) && holds(n.right)) keeps = true;
          });
          if (keeps) return "proxy";
          if (passes(rest)) return "decorator";
          const asked = condition;
          const tried = asked.type === "UnaryExpression" && asked.operator === "!" &&
            isCall(asked.argument) && isMember(asked.argument.callee) && asked.argument.callee.object.type === "ThisExpression";
          const alone = steps.length === 1 && !other && !tried;
          if (alone) return "proxy";
          return "chain_of_responsibility";
        }
        if (this.aboutHeld(condition, field, info) && !this.assignsField(then, field, info)) return optional();
        const last = this.lastStatement(step);
        if (last && last.type === "ThrowStatement") return "proxy";
        if (last && last.type === "ReturnStatement") {
          const value = last.argument;
          return !value || this.constant(value) || this.isKept(value) ? "proxy" : "chain_of_responsibility";
        }
        continue;
      }
      if (holds(step)) {
        const expr = step.type === "ReturnStatement" ? step.argument : step.type === "ExpressionStatement" ? step.expression : null;
        if (expr && expr.type === "ConditionalExpression") {
          const a = holds(expr.consequent);
          const b = holds(expr.alternate);
          if (a && b) return "decorator";
          if ((a && this.isKept(expr.alternate)) || (b && this.isKept(expr.consequent)) ||
              (a && this.constant(expr.alternate)) || (b && this.constant(expr.consequent))) return "proxy";
          if (a || b) return "chain_of_responsibility";
        }
        return "decorator";
      }
    }
    return "decorator";
  }

  assignsField(node, field, info) {
    let found = false;
    walk(node, n => {
      if (found) return false;
      if (n.type === "AssignmentExpression" && isMember(n.left) && n.left.object.type === "ThisExpression" &&
          !n.left.computed && propName(n.left.property) === field) found = true;
    });
    return found;
  }

  asksNext(body, field, info) {
    let found = false;
    walk(body, n => {
      if (found) return false;
      if ((n.type === "BinaryExpression" && /^(==|===|!=|!==)$/.test(n.operator) &&
           (n.left.type === "NullLiteral" || n.right.type === "NullLiteral" ||
            (n.left.type === "Identifier" && n.left.name === "undefined") || (n.right.type === "Identifier" && n.right.name === "undefined")) &&
           this.mentionsHeld(n, field, info)) ||
          n.type === "OptionalMemberExpression" && this.mentionsHeld(n, field, info)) found = true;
    });
    return found;
  }

  wrappers() {
    const rows = [];
    for (const info of this.classes.values()) {
      for (const method of info.methods.values()) {
        if (method.static || !method.node || method.noBody) continue;
        const body = method.node.body;
        if (!body) continue;
        const seen = new Set();
        walk(body, call => {
          if (!isCall(call)) return;
          if (!isMember(call.callee) || call.callee.computed) return;
          if (keyName(call.callee.property) !== method.name) return;
          const target = call.callee.object;
          if (!isMember(target) || target.computed || target.object.type !== "ThisExpression") return;
          const field = propName(target.property);
          if (!field) return;
          const how = info.late.has(field) ? "late" : info.set.has(field) ? "set" : info.given.has(field) ? "given" : null;
          if (!how) return;
          const key = field + ":" + lineOf(call);
          if (seen.has(key)) return;
          seen.add(key);
          const entry = info.late.get(field) || info.set.get(field) || info.given.get(field);
          const declared = info.fields.get(field);
          const typeName = (entry && entry.type && entry.type.name) || (declared && declared.type && declared.type.name) || null;
          let matched = null;
          const opaque = (entry && entry.type && entry.type.any) || (declared && declared.type && declared.type.any);
          if (typeName) matched = this.matchType(info, typeName, method.name);
          else if (!opaque) {
            const inferred = this.inferOwnInterface(info, method.name);
            if (inferred) matched = { of_type: inferred, exact: true };
            else if (info.set.has(field) || info.given.has(field)) {
              const heirs = this.below(info.full).filter(heir => this.hasMethodInTree(heir, method.name));
              if (heirs.length >= 2) matched = { of_type: info.full, exact: true };
            }
          }
          if (!matched) return;
          let kind = how === "late" ? "proxy" : this.wayOf(body, call, field, info, method);
          if (how === "set" && kind === "decorator" && this.asksNext(body, field, info)) kind = "chain_of_responsibility";
          rows.push({ kind, class: info.full, of_type: matched.of_type, file: info.file, line: lineOf(call), same: [method.name] });
        });
        // the next link comes with the call: handle(x, next) { return next.handle(x); }
        const params = new Map();
        for (const raw of method.node.params || []) {
          let p = raw;
          if (p.type === "AssignmentPattern") p = p.left;
          if (p.type === "TSParameterProperty") p = p.parameter;
          if (p.type === "Identifier") params.set(p.name, { node: p, type: this.typeOf(p.typeAnnotation, info.file).name });
        }
        if (params.size > 1) {
          walk(body, call => {
            if (!isCall(call)) return;
            let param = null;
            if (isMember(call.callee) && !call.callee.computed && call.callee.object.type === "Identifier") {
              const p = params.get(call.callee.object.name);
              if (p && keyName(call.callee.property) === method.name) {
                const byName = call.callee.object.name.toLowerCase().startsWith("next");
                const byType = p.type && (this.above(info.full).includes(p.type) || p.type === info.full);
                if (byName || byType) param = p;
              }
            } else if (call.callee.type === "Identifier") {
              const p = params.get(call.callee.name);
              if (p && call.callee.name.toLowerCase().startsWith("next")) param = p;
            }
            if (!param) return;
            rows.push({ kind: "chain_of_responsibility", class: info.full, of_type: null, file: info.file, line: lineOf(call), same: [method.name] });
          });
        }
      }
    }
    this.joinWrappers(rows);
  }

  joinWrappers(rows) {
    const groups = new Map();
    for (const row of rows) {
      const info = this.classes.get(row.class);
      if (!info) continue;
      let kind = row.kind;
      let ofType = row.of_type;
      const above = this.above(row.class);
      const same = new Set(row.same || []);
      if (ofType === row.class && kind === "composite") {
        if (!this.below(row.class).length) continue;
      } else if (ofType === row.class) {
        const heirs = this.below(row.class).filter(heir => [...same].some(m => this.methodsOfType(heir).has(m)));
        if (heirs.length < 2) continue;
      } else if (ofType !== null && !above.includes(ofType)) {
        const both = kind !== "decorator"
          ? this.above(ofType).filter(parent => above.includes(parent) && [...same].some(m => this.methodsOfType(parent).has(m)))
          : [];
        if (!both.length) continue;
        kind = kind === "composite" ? kind : "proxy";
        ofType = both[0];
      }
      if (ofType && ofType !== row.class && same.size) {
        const can = this.methodsOfType(ofType);
        const shared = [...same].filter(m => can.has(m)).length;
        if (2 * shared < can.size) continue;
      }
      if (ofType === null && (kind === "visitor" || kind === "chain_of_responsibility")) {
        const shared = above.filter(parent => [...same].some(m => this.methodsOfType(parent).has(m)));
        if (!shared.length && kind !== "visitor") continue;
        ofType = shared.length ? shared[shared.length - 1] : row.class;
      }
      const key = kind + "\u0000" + (ofType || row.class);
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push({ ...row, kind, of_type: ofType });
    }
    for (const all of groups.values()) {
      const first = all[0];
      const parts = new Set(all.map(one => one.class));
      if (first.kind === "decorator" || first.kind === "chain_of_responsibility") {
        for (const one of all) for (const heir of this.below(one.class)) parts.add(heir);
      }
      const owner = this.byName.get(first.class);
      this.addGroup(owner, first.kind, first.of_type, first.file, first.line, [...parts]);
    }
  }

  composites() {
    const rows = [];
    for (const info of this.classes.values()) {
      for (const method of info.methods.values()) {
        if (method.static || !method.node || method.noBody) continue;
        const body = method.node.body;
        if (!body) continue;
        const seen = new Set();
        const fieldOf = node => {
          if (!isMember(node) || node.computed || node.object.type !== "ThisExpression") return null;
          const name = propName(node.property);
          if (!name) return null;
          return info.fields.has(name) || info.given.has(name) || info.set.has(name) || info.late.has(name) || info.created.has(name) ? name : null;
        };
        const elementOf = field => {
          const entry = info.given.get(field) || info.set.get(field) || info.late.get(field);
          const declared = info.fields.get(field);
          const type = (declared && declared.type && (declared.type.list || declared.type.name) ? declared.type : null) ||
            (entry && entry.type && (entry.type.list || entry.type.name) ? entry.type : null);
          if (type && type.list && type.element) return type.element;
          if (type && type.name) return type.name;
          if (type && type.any) return null;
          return this.inferOwnInterface(info, method.name);
        };
        const calls = (node, variable) => {
          let found = false;
          walk(node, n => {
            if (found) return false;
            if (isCall(n) && isMember(n.callee) && !n.callee.computed && keyName(n.callee.property) === method.name &&
                n.callee.object.type === "Identifier" && n.callee.object.name === variable) found = true;
          });
          return found;
        };
        const record = (place, field) => {
          const key = field + ":" + lineOf(place);
          if (seen.has(key)) return;
          seen.add(key);
          const element = elementOf(field);
          if (!element) return;
          const matched = this.matchType(info, element, method.name);
          if (!matched) return;
          rows.push({ kind: "composite", class: info.full, of_type: matched.of_type, file: info.file, line: lineOf(place), same: [method.name] });
        };
        walk(body, node => {
          if (node.type === "ForOfStatement") {
            const field = fieldOf(node.right);
            if (!field) return;
            let variable = null;
            if (node.left.type === "VariableDeclaration" && node.left.declarations.length === 1) {
              const id = node.left.declarations[0].id;
              if (id.type === "Identifier") variable = id.name;
            } else if (node.left.type === "Identifier") variable = node.left.name;
            if (variable && calls(node.body, variable)) record(node, field);
          } else if (isCall(node) && isMember(node.callee) && !node.callee.computed &&
                     /^(forEach|map)$/.test(keyName(node.callee.property) || "") && node.arguments.length) {
            const field = fieldOf(node.callee.object);
            const fn = node.arguments[0];
            if (!field || !fn || !(isFunction(fn) || fn.type === "Identifier")) return;
            let variable = null;
            if (fn.type === "Identifier") variable = fn.name;
            else if (fn.params && fn.params[0] && fn.params[0].type === "Identifier") variable = fn.params[0].name;
            if (!variable) return;
            const inside = fn.type === "Identifier" ? null : fn.body;
            if (inside ? calls(inside, variable) : this.callsNamed(body, fn.name, method.name)) record(node, field);
          }
        });
      }
    }
    this.joinWrappers(rows);
  }

  callsNamed(body, functionName, methodName) {
    let found = false;
    walk(body, n => {
      if (found) return false;
      if (isCall(n) && isMember(n.callee) && keyName(n.callee.property) === functionName) found = true;
    });
    return found;
  }


  visitors() {
    const rows = [];
    for (const info of this.classes.values()) {
      for (const method of info.methods.values()) {
        if (method.static || !method.node || method.noBody) continue;
        const body = method.node.body;
        if (!body) continue;
        const params = new Set();
        for (const raw of method.node.params || []) {
          let p = raw;
          if (p.type === "AssignmentPattern") p = p.left;
          if (p.type === "TSParameterProperty") p = p.parameter;
          if (p.type === "Identifier") params.add(p.name);
        }
        const seen = new Set();
        walk(body, call => {
          if (!isCall(call) || !isMember(call.callee) || call.callee.computed) return;
          const visitor = call.callee.object;
          if (!visitor || visitor.type !== "Identifier" || !params.has(visitor.name)) return;
          const name = keyName(call.callee.property);
          if (!name || !name.startsWith("visit")) return;
          if (!call.arguments.length || call.arguments[0].type !== "ThisExpression") return;
          const key = visitor.name + ":" + lineOf(call);
          if (seen.has(key)) return;
          seen.add(key);
          rows.push({ kind: "visitor", class: info.full, of_type: null, file: info.file, line: lineOf(call), same: [method.name] });
        });
      }
    }
    this.joinWrappers(rows);
  }


  /** Function declarations and functions kept in module variables. */
  moduleFunctions(file) {
    const out = new Map();
    const tree = this.asts.get(file);
    if (!tree) return out;
    for (const raw of tree.body) {
      let s = raw;
      if ((s.type === "ExportNamedDeclaration" || s.type === "ExportDefaultDeclaration") && s.declaration) s = s.declaration;
      if (s.type === "FunctionDeclaration" && s.id) out.set(s.id.name, moduleOf(file) + "." + s.id.name);
      else if (s.type === "VariableDeclaration") {
        for (const v of s.declarations)
          if (v.id.type === "Identifier" && v.init && isFunction(v.init)) out.set(v.id.name, moduleOf(file) + "." + v.id.name);
      }
    }
    return out;
  }

  knownPipes() {
    const out = this.knownParts();
    for (const info of this.classes.values())
      for (const name of info.methods.keys()) if (name !== "constructor") out.add(info.full + "." + name);
    return out;
  }

  pipes() {
    const known = this.knownPipes();
    const rows = [];
    for (const [file, tree] of this.asts) {
      const module = moduleOf(file);
      const moduleFns = this.moduleFunctions(file);
      const readBody = (body, local, home, fullName, startLine) => {
        const names = new Set(local.keys());
        const own = call => {
          if (!isCall(call)) return null;
          if (call.callee.type === "Identifier") return names.has(call.callee.name) ? local.get(call.callee.name) : null;
          if (isMember(call.callee) && !call.callee.computed && call.callee.object.type === "ThisExpression") {
            const n = keyName(call.callee.property);
            return n && names.has(n) ? local.get(n) : null;
          }
          return null;
        };
        const called = call => {
          const mine = own(call);
          if (mine) return mine;
          if (isCall(call) && call.callee && (call.callee.type === "Identifier" || isMember(call.callee)))
            return this.resolveName(call.callee, file);
          return null;
        };
        const through = (call, variable) => {
          if (!isCall(call)) return [];
          const given = call.arguments || [];
          const inner = given.filter(a => isCall(a) && through(a, variable).length);
          const mine = called(call);
          if (!mine) return [];
          const takes = inner.length || given.some(a => a.type === "Identifier" && a.name === variable);
          if (!takes) return [];
          return (inner.length ? through(inner[0], variable) : []).concat([mine]);
        };
        const kept = new Map();
        const changed = new Map();
        const add = (map, name, values) => {
          if (!name || !values.length) return;
          if (!map.has(name)) map.set(name, []);
          map.get(name).push(...values);
        };
        const read = steps => {
          for (const step of steps) {
            if (step.type === "IfStatement" && !step.alternate) {
              const body = step.consequent.type === "BlockStatement" ? step.consequent.body : [step.consequent];
              const last = body[body.length - 1];
              if (last && !["ReturnStatement", "ContinueStatement", "BreakStatement", "ThrowStatement"].includes(last.type)) read(body);
            } else if (step.type === "ExpressionStatement" && step.expression.type === "AssignmentExpression" && step.expression.operator === "=" &&
                       step.expression.left.type === "Identifier") {
              add(kept, step.expression.left.name, through(step.expression.right, step.expression.left.name));
            } else if (step.type === "ExpressionStatement" && isCall(step.expression) && step.expression.arguments.length &&
                       step.expression.arguments[0].type === "Identifier") {
              const mine = called(step.expression);
              if (mine) add(changed, step.expression.arguments[0].name, [mine]);
            }
          }
        };
        read(body.type === "BlockStatement" ? body.body : [body]);
        for (const [name, steps] of kept) {
          if (new Set(steps).size < 2) continue;
          const all = [...new Set([...steps, ...(changed.get(name) || [])])];
          const parts = new Set(all.filter(one => known.has(one) && one !== fullName));
          if (parts.size >= 3) rows.push({ file, line: startLine, name: fullName, parts: [...parts].sort() });
        }
      };
      // module-level functions
      const moduleLocal = new Map(moduleFns);
      for (const raw of tree.body) {
        let s = raw;
        if ((s.type === "ExportNamedDeclaration" || s.type === "ExportDefaultDeclaration") && s.declaration) s = s.declaration;
        if (s.type === "FunctionDeclaration" && s.id) readBody(s.body, moduleLocal, module, moduleLocal.get(s.id.name), lineOf(s));
        else if (s.type === "VariableDeclaration") {
          for (const v of s.declarations)
            if (v.id.type === "Identifier" && v.init && isFunction(v.init)) readBody(v.init.body, moduleLocal, module, moduleLocal.get(v.id.name), lineOf(v.init));
        }
      }
      // class methods
      for (const info of this.classes.values()) {
        if (info.file !== file) continue;
        const local = new Map();
        for (const m of info.methods.values()) local.set(m.name, info.full + "." + m.name);
        for (const m of info.methods.values()) {
          if (!m.node || m.noBody || !m.node.body) continue;
          readBody(m.node.body, local, info.full, info.full + "." + m.name, lineOf(m.node));
        }
      }
    }
    for (const row of rows) {
      const owner = this.ownerOf(row.file);
      if (owner) this.addGroup(owner, "pipes_and_filters", row.name, row.file, row.line, row.parts);
    }
  }


  factories() {
    const rows = new Map(); // parent::method -> {parent, method, line, parts}
    const calledBy = new Map(); // class -> method -> line of a call on this
    for (const info of this.classes.values()) {
      const read = body => {
        if (!body) return;
        walk(body, call => {
          if (!isCall(call) || !isMember(call.callee) || call.callee.computed) return;
          if (call.callee.object.type !== "ThisExpression") return;
          const name = keyName(call.callee.property);
          if (!name) return;
          if (!calledBy.has(info.full)) calledBy.set(info.full, new Map());
          if (!calledBy.get(info.full).has(name)) calledBy.get(info.full).set(name, lineOf(call));
        });
      };
      for (const method of info.methods.values()) {
        if (!method.node || method.noBody) continue;
        read(method.node.body);
      }
      if (info.ctor) read(info.ctor.body);
    }
    for (const info of this.classes.values()) {
      for (const method of info.methods.values()) {
        if (!method.node || method.noBody) continue;
        const body = method.node.body;
        if (!body) continue;
        const made = [];
        let bad = false;
        let returns = 0;
        walk(body, n => {
          if (n.type !== "ReturnStatement") return;
          returns++;
          const value = n.argument;
          if (!value || value.type !== "NewExpression") {
            bad = true;
            return;
          }
          const name = this.resolveName(value.callee, info.file);
          if (!name || !this.classes.has(name)) bad = true;
          else made.push(name);
        });
        if (!returns || bad || !made.length) continue;
        for (const parent of this.above(info.full)) {
          const parentInfo = this.classes.get(parent);
          if (!parentInfo) continue;
          if (!parentInfo.methods.has(method.name)) continue;
          const line = calledBy.get(parent)?.get(method.name);
          if (line === undefined) continue;
          const key = parent + "::" + method.name;
          if (!rows.has(key)) rows.set(key, { parent, method: method.name, line, parts: new Set(), file: parentInfo.file });
          rows.get(key).parts.add(info.full);
        }
      }
    }
    for (const one of rows.values()) {
      if (one.parts.size < 3) continue;
      const owner = this.byName.get(one.parent);
      this.addGroup(owner, "factory_method", one.parent + "::" + one.method, one.file, one.line, [...one.parts]);
    }
  }


  fieldTypeName(info, field) {
    if (!info || !field) return null;
    const declared = info.fields.get(field);
    if (declared && declared.type && declared.type.name) return declared.type.name;
    for (const map of [info.given, info.set, info.late]) {
      const entry = map.get(field);
      if (entry && entry.type && entry.type.name) return entry.type.name;
    }
    return info.created.get(field) || null;
  }

  parentFromType(typeName, method) {
    if (!typeName) return null;
    for (const one of [typeName, ...this.above(typeName)])
      if (this.methodsOfType(one).has(method) && this.below(one).length >= 3) return one;
    return null;
  }

  states() {
    const classes = this.classes;
    // a context calls a method on the object it keeps in a field
    const calls = new Map();
    for (const info of classes.values()) {
      for (const method of info.methods.values()) {
        if (!method.node || method.noBody) continue;
        const body = method.node.body;
        if (!body) continue;
        walk(body, call => {
          if (!isCall(call) || !isMember(call.callee) || call.callee.computed) return;
          const object = call.callee.object;
          if (!isMember(object) || object.computed || object.object.type !== "ThisExpression") return;
          const F = propName(object.property);
          const M = keyName(call.callee.property);
          if (!F || !M) return;
          const key = info.full + "|" + F + "|" + M;
          if (!calls.has(key)) calls.set(key, { C: info.full, F, M, file: info.file, line: lineOf(call) });
        });
      }
    }
    // setters of the context: setState(state) { this.state = state; }
    const setters = new Map();
    for (const info of classes.values()) {
      const map = new Map();
      for (const method of info.methods.values()) {
        if (!method.node || method.noBody || !method.node.body) continue;
        const raw = method.node.params || [];
        if (raw.length !== 1) continue;
        let p = raw[0];
        if (p.type === "AssignmentPattern") p = p.left;
        if (p.type === "TSParameterProperty") p = p.parameter;
        if (p.type !== "Identifier") continue;
        walk(method.node.body, n => {
          if (n.type !== "AssignmentExpression" || n.operator !== "=") return;
          if (!isMember(n.left) || n.left.computed || n.left.object.type !== "ThisExpression") return;
          if (n.right.type !== "Identifier" || n.right.name !== p.name) return;
          const F = propName(n.left.property);
          if (F) map.set(method.name, F);
        });
      }
      if (map.size) setters.set(info.full, map);
    }
    const transition = (Sinfo, method, line, target, X, extra) => {
      if (!target || !X || !classes.has(X)) return null;
      return { S: Sinfo.full, M: method.name, line, X, target, ...extra };
    };
    const parseTarget = (object, Sinfo, params) => {
      if (object.type === "Identifier" && params.has(object.name))
        return { kind: "param", name: object.name, type: params.get(object.name) };
      if (isMember(object) && !object.computed && object.object.type === "ThisExpression") {
        const ctxField = propName(object.property);
        if (ctxField) return { kind: "thisField", field: ctxField, type: this.fieldTypeName(Sinfo, ctxField) };
      }
      return null;
    };
    const transitions = [];
    for (const Sinfo of classes.values()) {
      for (const method of Sinfo.methods.values()) {
        if (!method.node || method.noBody) continue;
        const body = method.node.body;
        if (!body) continue;
        const params = new Map();
        for (const raw of method.node.params || []) {
          let p = raw;
          if (p.type === "AssignmentPattern") p = p.left;
          if (p.type === "TSParameterProperty") p = p.parameter;
          if (p.type === "Identifier") params.set(p.name, this.typeOf(p.typeAnnotation, Sinfo.file).name);
        }
        const made = new Map();
        walk(body, n => {
          if (n.type === "VariableDeclarator" && n.id.type === "Identifier" && n.init && n.init.type === "NewExpression") {
            const name = this.newType(n.init, Sinfo.file);
            if (name) made.set(n.id.name, name);
          }
        });
        const classOf = node => {
          if (!node) return null;
          if (node.type === "NewExpression") return this.newType(node, Sinfo.file);
          if (node.type === "Identifier" && made.has(node.name)) return made.get(node.name);
          return null;
        };
        walk(body, n => {
          if (n.type === "AssignmentExpression" && n.operator === "=" && isMember(n.left) && !n.left.computed) {
            const F = propName(n.left.property);
            const target = parseTarget(n.left.object, Sinfo, params);
            const X = classOf(n.right);
            if (F && target && X) {
              const one = transition(Sinfo, method, lineOf(n), target, X, { F, setter: null });
              if (one) transitions.push(one);
            }
          } else if (isCall(n) && isMember(n.callee) && !n.callee.computed && n.arguments.length) {
            const setterName = keyName(n.callee.property);
            const target = parseTarget(n.callee.object, Sinfo, params);
            const X = classOf(n.arguments[0]);
            if (setterName && target && X) {
              const one = transition(Sinfo, method, lineOf(n), target, X, { F: null, setter: setterName });
              if (one) transitions.push(one);
            }
          }
        });
      }
    }
    const resolved = [];
    for (const tr of transitions) {
      const targetType = tr.target.type;
      let candidates = [];
      if (tr.setter) {
        for (const entry of calls.values()) {
          if (entry.M !== tr.M) continue;
          const F = setters.get(entry.C)?.get(tr.setter);
          if (F !== entry.F) continue;
          if (targetType && entry.C !== targetType) continue;
          candidates.push(entry);
        }
      } else {
        for (const entry of calls.values()) {
          if (entry.F !== tr.F || entry.M !== tr.M) continue;
          if (targetType && entry.C !== targetType) continue;
          candidates.push(entry);
        }
      }
      const compatible = entry => {
        const info = classes.get(entry.C);
        if (!info) return false;
        if (!tr.setter && !(info.fields.has(entry.F) || info.given.has(entry.F) || info.set.has(entry.F) || info.late.has(entry.F) || info.created.has(entry.F)))
          return false;
        const T = this.fieldTypeName(info, entry.F);
        if (!T) return true;
        const holds = name => T === name || this.above(name).includes(T);
        return holds(tr.S) && holds(tr.X);
      };
      candidates = candidates.filter(compatible);
      if (candidates.length > 1) {
        const depth = entry => {
          const T = this.fieldTypeName(classes.get(entry.C), entry.F);
          return T ? this.above(T).length : -1;
        };
        const best = Math.max(...candidates.map(depth));
        const top = candidates.filter(entry => depth(entry) === best);
        if (top.length === 1) candidates = top;
        else candidates = [];
      }
      if (candidates.length !== 1) continue;
      const entry = candidates[0];
      resolved.push({ ...tr, C: entry.C, F: tr.setter ? setters.get(entry.C).get(tr.setter) : tr.F, contextLine: entry.line, contextFile: entry.file });
    }
    const groups = new Map();
    for (const tr of resolved) {
      const key = tr.C + "|" + tr.F + "|" + tr.M;
      if (!groups.has(key)) groups.set(key, { C: tr.C, F: tr.F, M: tr.M, file: tr.contextFile, line: tr.contextLine, transitions: [] });
      groups.get(key).transitions.push(tr);
    }
    const found = new Map();
    for (const group of groups.values()) {
      const info = classes.get(group.C);
      const T = this.fieldTypeName(info, group.F);
      let P = T ? this.parentFromType(T, group.M) : null;
      if (!P) {
        let common = null;
        for (const tr of group.transitions) {
          const parents = [tr.S, ...this.above(tr.S)].filter(parent =>
            this.methodsOfType(parent).has(group.M) && this.below(parent).length >= 3 &&
            (tr.X === parent || this.below(parent).includes(tr.X)));
          common = common === null ? new Set(parents) : new Set([...common].filter(one => parents.includes(one)));
        }
        if (!common || !common.size) continue;
        P = [...common].sort((a, b) => this.above(b).length - this.above(a).length)[0];
      }
      if (!P || !this.methodsOfType(P).has(group.M) || this.below(P).length < 3) continue;
      const states = new Set();
      for (const tr of group.transitions) {
        if (tr.S !== P && !this.below(P).includes(tr.S)) continue;
        if (tr.X !== P && !this.below(P).includes(tr.X)) continue;
        states.add(tr.S);
      }
      if (states.size < 3) continue;
      if (!found.has(P)) found.set(P, { file: group.file, line: group.line, owner: classes.get(group.C)?.record, parts: new Set() });
      for (const one of states) found.get(P).parts.add(one);
    }
    for (const [P, one] of found) this.addGroup(one.owner, "state", P, one.file, one.line, [...one.parts]);
  }

  createsClass(node, info) {
    if (!node || node.type !== "NewExpression") return false;
    if (node.callee.type === "ThisExpression") return true;
    const name = this.resolveName(node.callee, info.file);
    return name === info.full || (node.callee.type === "Identifier" && node.callee.name === info.local);
  }

  staticField(node, info) {
    if (!node) return null;
    if (node.type === "AssignmentExpression") return this.staticField(node.left, info);
    if (!isMember(node) || node.computed) return null;
    const name = propName(node.property);
    if (!name) return null;
    if (node.object.type === "ThisExpression") return info.fields.get(name)?.static ? name : name;
    if (node.object.type === "Identifier" && (node.object.name === info.local || node.object.name === info.full.split(".").pop())) return name;
    if (node.object.type === "Identifier") {
      const resolved = this.resolveName(node.object, info.file);
      if (resolved === info.full) return name;
    }
    return null;
  }

  whenEmpty(node, field, info) {
    // the assignment itself is the nullish/logical assignment, or it stands inside if (!Class.field)
    if (node.type === "AssignmentExpression" && (node.operator === "??=" || node.operator === "||=")) return true;
    let cur = node;
    let up = node.parent;
    while (up) {
      if (up.type === "IfStatement") {
        return this.mentionsField(up.test, field, info);
      }
      if (up.type === "LogicalExpression" && (up.operator === "??" || up.operator === "||")) {
        return this.mentionsField(up.left, field, info);
      }
      if (up.type === "ConditionalExpression") return this.mentionsField(up.test, field, info);
      if (up.type === "BlockStatement" || up.type === "Program") {
        const index = up.body.indexOf(cur);
        for (let i = 0; i < index; i++) {
          const step = up.body[i];
          if (step.type === "IfStatement" && this.presentTest(step.test, field, info) &&
              this.returnsFieldIn(step.consequent, field, info)) return true;
        }
        break;
      }
      cur = up;
      up = up.parent;
    }
    return false;
  }

  presentTest(test, field, info) {
    if (!test || (test.type === "UnaryExpression" && test.operator === "!")) return false;
    if (test.type === "BinaryExpression" && /^(==|===|!=|!==)$/.test(test.operator)) {
      const other = test.left.type === "Identifier" || test.left.type === "MemberExpression" ? test.right : test.left;
      const nullish = other.type === "NullLiteral" || (other.type === "Identifier" && other.name === "undefined");
      if (nullish) return test.operator === "!=" || test.operator === "!==";
    }
    return this.mentionsField(test, field, info);
  }

  returnsFieldIn(node, field, info) {
    let found = false;
    walk(node, n => {
      if (found) return false;
      if (n.type === "ReturnStatement" && n.argument && this.staticField(n.argument, info) === field) found = true;
    });
    return found;
  }

  mentionsField(node, field, info) {
    let found = false;
    walk(node, n => {
      if (found) return false;
      if (this.staticField(n, info) === field) found = true;
    });
    return found;
  }
}

function join(records, root, files) {
  const signs = new Signs(records, root, files);
  signs.join();
}

module.exports = { join, lineOf, isCall, isMember, isFunction, walk, keyName, propName, children, moduleOf };
