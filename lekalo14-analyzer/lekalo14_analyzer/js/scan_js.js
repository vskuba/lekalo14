#!/usr/bin/env node
// Mechanical facts of a JavaScript project: classes, modules, links. Reads only.
// usage: scan_js.js ROOT OUT DIR [DIR ...]
"use strict";
const fs = require("fs"),
  path = require("path"),
  { parse } = require("./vendor/babel-parser/lib/index.js");

const SKIP = new Set([".git", "node_modules", "dist", "build", "coverage", "vendor"]);
const SOURCE = /\.(?:js|jsx|mjs|cjs|ts|tsx)$/;
const NOT_SOURCE = /\.min\.js$|\.d\.ts$/;
// Linguist's minified measure, JavaScript only: bytes per line above 110 is built,
// not written by hand. Nobody builds into .ts, .tsx or .jsx, so those stay read
// however long their lines are (a hand-written .ts with long SQL still counts).
const BUILT_AVG_LINE = 110;
const BUILT_EXT = /\.(?:js|mjs|cjs)$/;

// the libraries that tell what a call on them means
const FAMILIES = {
  http: /^(superagent|axios|got|node-fetch|request|request-promise|http|https|ky|undici)$/,
  file: /^(node:)?(fs|fs\/promises|fs-extra)$/,
  db: /^(mongoose|mongodb|pg|mysql2?|knex|sequelize|typeorm|@prisma\/client|redis|ioredis)$/,
  secret: /^(node:)?(crypto|crypto-js|bcrypt|bcryptjs|jsonwebtoken|jose)$/,
  random: /^(faker|@faker-js\/faker|uuid|nanoid|chance)$/,
  date: /^(moment|dayjs|date-fns|luxon)$/,
  route: /^(express|fastify|koa-router|@koa\/router|@hapi\/hapi)$/,
  log: /^(winston|pino|loglevel|bunyan)$/,
};
const TESTS = /^(it|test|specify|fit|xit)$/,
  AROUND = /^(beforeAll|beforeEach|afterAll|afterEach|before|after)$/,
  SUITES = /^(describe|fdescribe|xdescribe|context|suite)$/;
const isFunction = n =>
  !!n &&
  /^(FunctionDeclaration|FunctionExpression|ArrowFunctionExpression|ObjectMethod|ClassMethod|ClassPrivateMethod)$/.test(n.type);
const isNode = n => n && typeof n.type === "string";
const lineOf = n => n.loc.start.line;

function children(n) {
  const out = [];
  for (const k of Object.keys(n)) {
    if (k === "loc" || /Comments$|^errors$|^tokens$/.test(k)) continue;
    const v = n[k];
    if (Array.isArray(v)) out.push(...v.filter(isNode));
    else if (isNode(v)) out.push(v);
  }
  return out;
}
function walk(n, see) {
  if (see(n) === false) return;
  for (const c of children(n)) walk(c, see);
}
const isMember = n => !!n && (n.type === "MemberExpression" || n.type === "OptionalMemberExpression");
const isCall = n => !!n && (n.type === "CallExpression" || n.type === "OptionalCallExpression");
const keyName = k =>
  !k
    ? null
    : k.type === "Identifier"
      ? k.name
      : k.type === "StringLiteral"
        ? k.value
        : k.type === "PrivateName"
          ? k.id.name
          : null;
const lastName = n => (!n ? null : n.type === "Identifier" ? n.name : isMember(n) && !n.computed ? keyName(n.property) : null);
function rootName(n) {
  while (isMember(n) || isCall(n)) n = isCall(n) ? n.callee : n.object;
  return n.type === "Identifier" ? n.name : n.type === "ThisExpression" ? "this" : null;
}
const required = n =>
  isCall(n) &&
  ((n.callee.type === "Identifier" && n.callee.name === "require") || n.callee.type === "Import") &&
  n.arguments[0] &&
  n.arguments[0].type === "StringLiteral"
    ? n.arguments[0].value
    : null;

/** What the names of a file stand for: the module every imported name comes from. */
function importsOf(tree) {
  const from = new Map(),
    all = new Set();
  const names = (pattern, source) =>
    walk(pattern, n => {
      if (n.type === "ObjectProperty") return (names(n.value, source), false);
      if (n.type === "Identifier") from.set(n.name, source);
    });
  walk(tree, n => {
    if (
      n.type === "ImportDeclaration" ||
      ((n.type === "ExportNamedDeclaration" || n.type === "ExportAllDeclaration") && n.source)
    ) {
      all.add(n.source.value);
      for (const s of n.specifiers || []) if (s.local) from.set(s.local.name, n.source.value);
    }
    const plain = required(n);
    if (plain) all.add(plain);
    if (n.type === "VariableDeclarator" && n.init) {
      // `require("x")`, `require("x").part` and `await import("x")`; what a library makes stays of its family
      let source = null;
      walk(n.init, c => {
        if (isFunction(c)) return false;
        if (source === null) source = required(c);
      });
      if (source === null && (isCall(n.init) || isMember(n.init) || n.init.type === "NewExpression")) {
        const root = rootName(n.init.type === "NewExpression" ? n.init.callee : n.init);
        if (from.has(root) && !from.get(root).startsWith(".")) source = from.get(root);
      }
      if (source !== null) names(n.id, source);
    }
  });
  return { from, all };
}

const CALLS = [
  // criterion, name of the call, families the receiver must come from (or none)
  ["collect", /^(map|filter|reduce|reduceRight|flatMap|some|every|findIndex)$/],
  ["loop", /^forEach$/],
  ["sort", /^sort$/],
  [
    "text",
    /^(split|join|replace|replaceAll|trim|trimStart|trimEnd|substring|substr|padStart|padEnd|startsWith|endsWith|toUpperCase|toLowerCase|toFixed)$/,
  ],
  ["regex", /^(match|matchAll)$/],
  ["cast", /^toString$/],
  ["failure", /^catch$/],
  ["finally", /^finally$/],
  ["async", /^then$/],
  ["remote", /^(get|post|put|delete|patch|head|options|request)$/, "http"],
  ["file", /./, "file"],
  [
    "store",
    /^(find|findOne|findMany|findAll|save|create|insert|insertOne|update|updateOne|delete|deleteOne|remove|query|get|set|exec)$/,
    "db",
  ],
  ["sql", /^(query|select|where|andWhere|join|leftJoin|innerJoin|raw)$/, "db"],
  ["secret", /./, "secret"],
  ["random", /./, "random"],
  ["date", /./, "date"],
  ["log", /./, "log"],
  ["stream", /^(pipe|pipeline|createReadStream|createWriteStream)$/],
  ["event", /^(emit|dispatch|publish|dispatchEvent|postMessage)$/],
  ["click", /^addEventListener$/],
  ["ui", /^(querySelector|querySelectorAll|getElementById|getElementsByClassName|createElement|appendChild)$/],
  // a browser test works with the elements of the page through these
  ["ui", /^(click|sendKeys|getText|isPresent|isDisplayed|isEnabled|getAttribute|selectOption)$/],
  ["wait", /^(sleep|delay|wait|wait[A-Z]\w*)$/],
  ["status", /^(setStatus|updateStatus|changeStatus)$/],
  ["access", /^(hasPermission|isAllowed|isGranted|authorize|authenticate)$/],
  ["hide", /^(hide|mask|sanitize|redact)([A-Z]\w*)?$/],
  ["config", /^(getConfig|getSetting)$/],
];
const FREE = [
  ["cast", /^(parseInt|parseFloat|Number|String|Boolean|BigInt)$/],
  ["wait", /^(setTimeout|setInterval|sleep|delay|wait)$/],
  ["remote", /^(fetch|axios|got)$/],
  ["link", /^(encodeURIComponent|encodeURI|redirect)$/],
  ["secret", /^(btoa|atob)$/],
  ["throw", /^reject$/],
  ["hide", /^(hide|mask|sanitize|redact)([A-Z]\w*)?$/],
  ["random", /^(uuid|uuidv4|nanoid)$/],
  ["hook", /^(useState|useReducer|useContext|useRef)$/],
  ["effect", /^(useEffect|useLayoutEffect)$/],
  ["memo", /^(useMemo|useCallback|memo)$/],
];
const FULL = [
  ["format", /^JSON\.(parse|stringify)$|^(querystring|qs)\.(parse|stringify)$/],
  ["calc", /^Math\.(?!random$)\w+$/],
  ["random", /^Math\.random$/],
  ["date", /^Date\.(now|parse|UTC)$/],
  ["type", /^Array\.isArray$/],
  ["async", /^Promise\.(all|allSettled|race|any|resolve)$/],
  ["throw", /^Promise\.reject$/],
  ["log", /^(console|log|logger)\.\w+$/],
  ["bstore", /^(localStorage|sessionStorage)\.\w+$/],
  ["reply", /^(res|response|reply|ctx)\.(json|send|render|redirect|end)$/],
  ["dynamic", /^Reflect\.\w+$/],
];
const dotted = n => {
  const parts = [];
  while (isMember(n) && !n.computed) (parts.unshift(keyName(n.property)), (n = n.object));
  return n.type === "Identifier" ? [n.name, ...parts].join(".") : "";
};
const textual = n =>
  n.type === "StringLiteral" ||
  n.type === "TemplateLiteral" ||
  (n.type === "BinaryExpression" && n.operator === "+" && (textual(n.left) || textual(n.right)));

/** The criteria one node answers, without its children. */
function criteriaOf(n, at) {
  const out = [],
    say = (id, on = n) => out.push([id, lineOf(on)]);
  switch (n.type) {
    case "IfStatement": {
      const first = n.consequent.type === "BlockStatement" ? n.consequent.body[0] : n.consequent;
      say(first && first.type === "ThrowStatement" ? "guard" : "if");
      break;
    }
    case "SwitchCase":
      if (n.test) say("case");
      break;
    case "ConditionalExpression":
      say("ternary");
      break;
    case "LogicalExpression":
      if (n.operator !== "&&") say("coalesce");
      if (n.operator !== "??") say("logic");
      break;
    case "AssignmentPattern":
      say("coalesce");
      break;
    case "AssignmentExpression":
      if (n.operator === "??=" || n.operator === "||=") say("coalesce");
      if (isMember(n.left) && n.left.object.type === "ThisExpression" && !isFunction(n.right) && at.method !== "constructor")
        say("state");
      if (/^[-*/%]=$|^\*\*=$/.test(n.operator)) say("calc");
      break;
    case "BinaryExpression":
      if (n.operator === "instanceof") say("type");
      else if (
        /^([-*/%]|\*\*)$/.test(n.operator) ||
        (n.operator === "+" && !textual(n) && (n.left.type === "NumericLiteral" || n.right.type === "NumericLiteral"))
      )
        say("calc");
      else if (n.operator === "+" && textual(n)) say("text");
      break;
    case "TemplateLiteral":
      if (n.expressions.length) say("text");
      break;
    case "UnaryExpression":
      if (n.operator === "typeof") say("type");
      break;
    case "ForStatement":
    case "ForInStatement":
    case "ForOfStatement":
    case "WhileStatement":
    case "DoWhileStatement":
      say("loop");
      break;
    case "YieldExpression":
      say("generator");
      break;
    case "ObjectExpression":
      if (n.properties.filter(p => p.type === "ObjectProperty" && !p.computed).length >= 3) say("map");
      break;
    case "RegExpLiteral":
      say("regex");
      break;
    case "CatchClause":
      say("failure");
      break;
    case "ThrowStatement":
      say("throw");
      break;
    case "TryStatement":
      if (n.finalizer) say("finally", n.finalizer);
      break;
    case "AwaitExpression":
      say("async");
      break;
    case "Decorator":
      say("mark");
      break;
    case "TSAsExpression":
    case "TSTypePredicate":
      say("typed");
      break;
    case "JSXExpressionContainer":
      if (/^(Logical|Conditional)Expression$/.test(n.expression.type)) say("view");
      break;
    case "JSXAttribute":
      if (/^on[A-Z]/.test(n.name.name || "")) say("click");
      break;
    case "OptionalMemberExpression":
    case "MemberExpression": {
      if (n.optional) say("safe");
      const full = dotted(n);
      if (/^process\.env\.\w+$/.test(full)) say("config");
      if (full === "document.cookie") say("bstore");
      if (/(^|\.)\w*Status\.\w+$/.test(full) && /^[A-Z]/.test(keyName(n.property) || "")) say("status");
      break;
    }
    case "NewExpression": {
      const name = lastName(n.callee) || "";
      say("new");
      if (name === "Date") say("date");
      if (name === "RegExp") say("regex");
      if (name === "Promise") say("async");
      if (name === "URL") say("link");
      break;
    }
  }
  if (isFunction(n) && n.async) say("async");
  if (isCall(n)) {
    if (n.optional) say("safe");
    const callee = n.callee,
      name = lastName(callee),
      full = dotted(callee),
      root = rootName(callee);
    if (isMember(callee) && callee.computed && callee.property.type !== "NumericLiteral") say("dynamic");
    if (name) {
      if (isMember(callee)) {
        const source = at.from.get(root) || "";
        // the line of the name: a chain of calls stands on many lines
        const spot = callee.property;
        const known = FULL.filter(([, rule]) => rule.test(full)).map(([id]) => id);
        for (const id of known) say(id, spot);
        for (const [id, rule, family] of CALLS) {
          if (known.includes(id) || !rule.test(name)) continue;
          if (
            family &&
            !FAMILIES[family].test(source) &&
            !(family === "http" && /(agent|axios|https?|client)$/i.test(root || ""))
          )
            continue;
          if (family === "file" && callee.object.type !== "Identifier" && !isMember(callee.object)) continue;
          say(id, spot);
        }
        if (name === "find" && isFunction(n.arguments[0])) say("collect", spot);
        if (name === "test" && callee.object.type === "RegExpLiteral") say("regex", spot);
        if (
          /^(get|post|put|delete|patch|use|all|route)$/.test(name) &&
          n.arguments[0] &&
          n.arguments[0].type === "StringLiteral" &&
          n.arguments[0].value.startsWith("/") &&
          (FAMILIES.route.test(source) || /^(app|router|server)$/.test(root || ""))
        )
          say("route", spot);
        if (callee.object.type === "Identifier" && /^[A-Z]/.test(root) && (at.from.has(root) || at.classes.has(root)))
          say("static", spot);
      } else {
        for (const [id, rule] of FREE) if (rule.test(name)) say(id);
        // `element(by.css(…))` of a browser test finds an element as `querySelector` does
        if (name === "element" && isCall(n.arguments[0]) && rootName(n.arguments[0]) === "by") say("ui");
      }
      if (
        (callee.type === "Identifier" && at.names.includes(name)) ||
        (isMember(callee) && callee.object.type === "ThisExpression" && at.names.includes(name))
      )
        say("recursion");
    }
  }
  return out;
}

const parserOptions = file => ({
  sourceType: "unambiguous",
  allowReturnOutsideFunction: true,
  errorRecovery: false,
  plugins: [/\.tsx?$/.test(file) ? "typescript" : null, /\.ts$/.test(file) ? null : "jsx", "decorators-legacy"].filter(Boolean),
});

/** `this.name = function` directly in the body: the methods an old-style class gives its objects. */
function ownMethods(fn) {
  if (!isFunction(fn) || fn.type === "ArrowFunctionExpression" || fn.body.type !== "BlockStatement") return [];
  return fn.body.body.filter(
    s =>
      s.type === "ExpressionStatement" &&
      s.expression.type === "AssignmentExpression" &&
      isMember(s.expression.left) &&
      s.expression.left.object.type === "ThisExpression" &&
      isFunction(s.expression.right),
  );
}

function scanFile(root, rel) {
  const text = fs.readFileSync(path.join(root, rel), "utf8"),
    tree = parse(text, parserOptions(rel)).program,
    { from, all } = importsOf(tree),
    module = rel.replace(SOURCE, "").replace(/\./g, "_").split("/").join("."),
    records = [],
    classes = new Map(),
    done = new Set(); // functions that already are a method of their own
  const newRecord = (name, kind, lines, ext = []) => {
    const bare = () => Object.create(null); // a method may be called `constructor`
    const r = {
      name,
      kind,
      file: rel,
      ext,
      impl: [],
      lines,
      dec: 0,
      uses: {},
      ctor: [],
      new: [],
      methods: bare(),
      crit: bare(),
      span: bare(),
      hits: bare(),
      params: bare(),
    };
    records.push(r);
    return r;
  };
  const home = newRecord(module, "module", text.split("\n").length);
  const free = (record, name) => {
    let one = name,
      i = 2;
    while (Object.prototype.hasOwnProperty.call(record.span, one)) one = `${name} ${i++}`;
    return one;
  };
  function addMethod(record, wanted, nodes, span) {
    const name = free(record, wanted),
      at = { method: wanted, names: [wanted], from, classes };
    record.methods[name] = 0;
    record.span[name] = [span.loc.start.line, span.loc.end.line];
    record.params[name] = isFunction(nodes[0]) ? nodes[0].params.length : 0;
    const see = (n, first) => {
      if (!first && done.has(n)) return;
      if (!first && isFunction(n)) hit("closure", lineOf(n));
      for (const [id, line] of criteriaOf(n, at)) hit(id, line);
      if (isMember(n) || n.type === "Identifier") {
        const name2 = n.type === "Identifier" ? n.name : null;
        if (name2 && (from.has(name2) || classes.has(name2))) record.uses[name2] = (record.uses[name2] || 0) + 1;
      }
      if (n.type === "NewExpression" && lastName(n.callee)) record.new.push(lastName(n.callee));
      const inner = !first && isFunction(n) && n.id ? n.id.name : null;
      if (inner) at.names.push(inner);
      for (const c of children(n)) see(c, false);
      if (inner) at.names.pop();
    };
    function hit(id, line) {
      (record.hits[name] = record.hits[name] || []).push([id, line]);
      record.crit[name] = record.crit[name] || Object.create(null);
      record.crit[name][id] = (record.crit[name][id] || 0) + 1;
      record.methods[name]++;
      record.dec++;
    }
    for (const n of nodes) see(n, true);
  }
  const later = [];
  const method = (record, name, fn, span = fn) => {
    done.add(fn);
    later.push([record, name, [fn], span]);
  };
  // a class of the language, with the functions kept in its fields
  function takeClass(node, name) {
    done.add(node);
    const parent = node.superClass ? lastName(node.superClass) || rootName(node.superClass) : null,
      r = newRecord(
        `${module}.${name}`,
        node.abstract ? "abstract" : "class",
        node.loc.end.line - node.loc.start.line + 1,
        parent ? [parent] : [],
      );
    for (const i of node.implements || []) if (i.expression) r.impl.push(lastName(i.expression) || "");
    classes.set(name, r.name);
    const rest = [];
    for (const m of node.body.body) {
      if (isFunction(m)) method(r, keyName(m.key) || "computed", m);
      else if (isFunction(m.value)) method(r, keyName(m.key) || "computed", m.value, m);
      else rest.push(m);
    }
    if (rest.length) later.push([r, "fields", rest, node]);
    if (node.decorators) later.push([r, "marks", node.decorators, node.decorators[0]]);
    if (parent) r.uses[parent] = 1;
  }
  // a function that gives `this` its methods is a class written the old way
  function takeOldClass(fn, name) {
    const mine = ownMethods(fn);
    if (!mine.length) return false;
    const r = newRecord(`${module}.${name}`, "class", fn.loc.end.line - fn.loc.start.line + 1);
    classes.set(name, r.name);
    done.add(fn);
    for (const s of mine) method(r, keyName(s.expression.left.property) || "computed", s.expression.right, s);
    const rest = fn.body.body.filter(s => !mine.includes(s));
    if (rest.length) later.push([r, "constructor", rest, fn]);
    return true;
  }
  const takeFunction = (fn, name) => takeOldClass(fn, name) || method(home, name, fn);
  function takeValue(value, name) {
    if (!value) return;
    if (isFunction(value)) takeFunction(value, name);
    else if (value.type === "ClassExpression") takeClass(value, name);
    else if (value.type === "ObjectExpression")
      for (const p of value.properties) {
        if (p.type === "ObjectMethod") method(home, keyName(p.key) || "computed", p);
        else if (p.type === "ObjectProperty" && isFunction(p.value)) method(home, keyName(p.key) || "computed", p.value, p);
      }
  }
  // a test is a function named by its title; a suite only holds tests
  function takeTests(statement) {
    walk(statement, n => {
      if (isFunction(n) && done.has(n)) return false;
      if (!isCall(n)) return;
      const name = rootName(n.callee),
        fn = n.arguments.find(isFunction);
      if (!name || !fn || (n.callee.type !== "Identifier" && !/^(only|skip|each)$/.test(lastName(n.callee) || ""))) return;
      if (SUITES.test(name)) return;
      if (TESTS.test(name)) {
        const first = n.arguments[0];
        method(
          home,
          first.type === "StringLiteral"
            ? first.value
            : first.type === "TemplateLiteral"
              ? first.quasis.map(q => q.value.cooked).join("…")
              : "test",
          fn,
          n,
        );
        return false;
      }
      if (AROUND.test(name)) return (method(home, name, fn, n), false);
    });
  }
  for (const s of tree.body) {
    const d = /^Export(Named|Default)Declaration$/.test(s.type) && s.declaration ? s.declaration : s,
      fallback = path.basename(rel).replace(SOURCE, "");
    if (/^ClassDeclaration$|^ClassExpression$/.test(d.type)) takeClass(d, d.id ? d.id.name : fallback);
    else if (isFunction(d)) takeFunction(d, d.id ? d.id.name : fallback);
    else if (d.type === "ObjectExpression") takeValue(d, fallback);
    else if (d.type === "VariableDeclaration")
      for (const v of d.declarations) takeValue(v.init, v.id.type === "Identifier" ? v.id.name : fallback);
    else if (d.type === "ExpressionStatement" && d.expression.type === "AssignmentExpression") {
      const left = dotted(d.expression.left).split("."),
        proto = left.indexOf("prototype");
      if (proto > 0 && classes.has(left[proto - 1]) && isFunction(d.expression.right))
        method(
          records.find(r => r.name === classes.get(left[proto - 1])),
          left[left.length - 1],
          d.expression.right,
        );
      else
        takeValue(
          d.expression.right,
          left[left.length - 1] === "exports" || !left[left.length - 1] ? fallback : left[left.length - 1],
        );
    } else if (d.type === "ExpressionStatement") takeTests(d);
  }
  const top = tree.body.filter(
    s => !done.has(s) && !(s.declaration && done.has(s.declaration)) && s.type !== "ImportDeclaration",
  );
  if (top.length) later.push([home, "top level", top, { loc: { start: top[0].loc.start, end: top[top.length - 1].loc.end } }]);
  for (const one of later) addMethod(...one);
  if (!home.dec) {
    delete home.span["top level"];
    delete home.methods["top level"];
  }
  return { rel, module, records, from, all, classes };
}

/** The file a relative import points to. */
function resolved(root, rel, source, files) {
  if (!source.startsWith(".")) return null;
  const base = path.posix.normalize(path.posix.join(path.posix.dirname(rel), source));
  for (const tail of ["", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", "/index.js", "/index.ts", "/index.jsx", "/index.tsx"])
    if (files.has(base + tail)) return base + tail;
  return null;
}

function isBuilt(full, rel) {
  if (!BUILT_EXT.test(rel)) return false;
  const data = fs.readFileSync(full);
  if (!data.length) return false;
  const lines = data.filter(b => b === 10).length + (data.at(-1) === 10 ? 0 : 1);
  return data.length / lines > BUILT_AVG_LINE;
}

function sources(root, dirs) {
  const out = [];
  const visit = rel => {
    const full = path.join(root, rel),
      stat = fs.lstatSync(full);
    if (stat.isDirectory()) {
      if (rel === "." || !SKIP.has(path.basename(rel)))
        for (const one of fs.readdirSync(full).sort()) if (!one.startsWith(".")) visit(path.posix.join(rel, one));
    } else if (stat.isFile() && SOURCE.test(rel) && !NOT_SOURCE.test(rel) && !isBuilt(full, rel)) out.push(rel);
  };
  for (const one of dirs) visit(one);
  return [...new Set(out)];
}

function scan(root, dirs) {
  const files = sources(root, dirs),
    scanned = [],
    bad = [];
  for (const rel of files) {
    try {
      scanned.push(scanFile(root, rel));
    } catch (e) {
      bad.push(`${rel}: ${e.message}`);
    }
  }
  const byFile = new Map(scanned.map(s => [s.rel, s])),
    known = new Set(byFile.keys());
  for (const s of scanned) {
    const target = name => {
      if (s.classes.has(name)) return s.classes.get(name);
      const source = s.from.get(name);
      if (source === undefined) return name;
      const file = resolved(root, s.rel, source, known);
      if (!file) return source.startsWith(".") ? null : `${source.replace(/\./g, "_")}.${name}`;
      const other = byFile.get(file);
      return other.classes.get(name) || other.module;
    };
    for (const r of s.records) {
      r.uses = Object.entries(r.uses).reduce((all, [name, n]) => {
        const t = target(name);
        if (t && t !== r.name) all[t] = (all[t] || 0) + n;
        return all;
      }, {});
      r.ext = r.ext.map(target).filter(Boolean);
      r.impl = r.impl.map(target).filter(Boolean);
      r.new = [...new Set(r.new.map(target).filter(Boolean))];
    }
    // a file also uses what it only loads
    for (const source of s.all) {
      const file = resolved(root, s.rel, source, known);
      if (file && file !== s.rel) s.records[0].uses[byFile.get(file).module] = s.records[0].uses[byFile.get(file).module] || 1;
    }
  }
  const records = scanned.flatMap(s => s.records);
  require("./signs_js.js").join(records, root, files);
  return { records, files: files.length, bad };
}

module.exports = { scan };
if (require.main === module) {
  const [root, out, ...dirs] = process.argv.slice(2);
  if (!dirs.length) {
    console.error("usage: scan_js.js ROOT OUT DIR [DIR ...]");
    process.exit(2);
  }
  const { records, files, bad } = scan(root, dirs);
  fs.writeFileSync(out, JSON.stringify(records));
  console.log(`${files} files, ${records.length} records, bad ${bad.length}`);
  for (const one of bad.slice(0, 5)) console.log(one);
}
