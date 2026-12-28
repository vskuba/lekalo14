"use strict";
// Which file of the project an import means: './shop' beside the file, or a short name such as '@/shop',
// which the nearest tsconfig.json or jsconfig.json explains by `paths` and `baseUrl`.
// Anything else is a library.
const fs = require("fs"),
  path = require("path").posix;

const TAILS = ["", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", "/index.js", "/index.ts", "/index.jsx", "/index.tsx"];
const CONFIGS = ["tsconfig.json", "jsconfig.json", "tsconfig.base.json"];

/** The settings may hold comments and a comma too many. */
function parseSettings(raw) {
  const text = raw.replace(/("(?:\\.|[^"\\])*")|\/\/[^\n]*|\/\*[\s\S]*?\*\//g, (all, string) => string || "");
  return JSON.parse(text.replace(/("(?:\\.|[^"\\])*")|,(?=\s*[}\]])/g, (all, string) => string || ""));
}

class Paths {
  constructor(root, files) {
    this.root = root;
    this.files = files; // a Set of the files of the project
    this.configs = new Map(); // a config file => what it says, or null
    this.nearest = new Map(); // a folder => the config that rules it, or null
  }

  /** The file an import points to, or null when it is a library or is not there. */
  fileOf(rel, source) {
    if (source.startsWith(".")) return this.withTail(path.join(path.dirname(rel), source));
    const config = this.configOf(path.dirname(rel));
    if (!config) return null;
    let best = null;
    for (const [key, targets] of Object.entries(config.paths)) {
      const [head, tail] = key.split("*");
      const fits = tail === undefined ? source === key : source.length >= head.length + tail.length && source.startsWith(head) && source.endsWith(tail);
      if (fits && (!best || head.length > best.head.length)) best = { head, tail, targets };
    }
    for (const target of best ? [].concat(best.targets) : []) {
      const rest = best.tail === undefined ? "" : source.slice(best.head.length, source.length - best.tail.length);
      const found = this.withTail(path.join(config.home, String(target).replace("*", () => rest)));
      if (found) return found;
    }
    return config.baseUrl === null ? null : this.withTail(path.join(config.baseUrl, source));
  }

  withTail(base) {
    for (const tail of TAILS) if (this.files.has(base + tail)) return base + tail;
    // TypeScript names its own file by what it will be built to: './shop.js' is shop.ts
    const built = base.replace(/\.jsx?$/, "");
    if (built !== base) for (const tail of [".ts", ".tsx"]) if (this.files.has(built + tail)) return built + tail;
    return null;
  }

  /** The nearest config, going up from the folder, that says anything about paths. */
  configOf(folder) {
    if (this.nearest.has(folder)) return this.nearest.get(folder);
    let found = null;
    for (const name of CONFIGS) found = found || this.read(path.join(folder, name));
    if (!found && folder !== ".") found = this.configOf(path.dirname(folder));
    this.nearest.set(folder, found);
    return found;
  }

  read(rel) {
    if (this.configs.has(rel)) return this.configs.get(rel);
    this.configs.set(rel, null); // a config that extends itself ends here
    if (rel.startsWith("..")) return null; // nothing outside the project is read
    let data;
    try {
      data = parseSettings(fs.readFileSync(path.join(this.root, rel), "utf8"));
    } catch (e) {
      return null; // no such file, or not a config
    }
    const beside = (one, name) => path.join(path.dirname(rel), one.endsWith(".json") ? one : one + name);
    const options = data.compilerOptions || {};
    let said = null;
    if (options.paths || options.baseUrl) {
      const baseUrl = options.baseUrl ? path.join(path.dirname(rel), options.baseUrl) : null;
      said = { paths: options.paths || {}, home: baseUrl || path.dirname(rel), baseUrl };
    }
    const local = [].concat(data.extends || []).filter(one => typeof one === "string" && one.startsWith("."));
    for (const one of local.reverse()) {
      const above = this.read(beside(one, ".json"));
      if (!said) said = above;
      else if (above && !options.paths) said = { ...said, paths: above.paths, home: above.home };
    }
    // a config that only lists the parts of the project: tsconfig.app.json holds the paths
    for (const one of said ? [] : data.references || []) said = said || (one && one.path ? this.read(beside(one.path, "/tsconfig.json")) : null);
    this.configs.set(rel, said);
    return said;
  }
}

module.exports = { Paths };
