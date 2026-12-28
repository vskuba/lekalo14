// The files a found pattern would have: who chooses, the contract, the shared code, the variants. Approximate on purpose.

// The words of a name: InatecResponseManager, card_data
const wordsOf = name => name.match(/[A-Z]+(?![a-z])|[A-Z]?[a-z0-9]+|[^A-Za-z0-9]+/g) || [name];

// What all names end with, by whole words: InatecResponseManager, NuveiResponseManager -> ResponseManager
function commonEnding(names) {
  if (names.every(n => n == names[0])) return names[0];
  const words = names.map(wordsOf);
  let n = 0;
  while (words.every(w => n < w.length - 1 && w.at(-1 - n) == words[0].at(-1 - n))) n++;
  return n ? words[0].slice(-n).join("") : "";
}

// The place of files as one path, {name} where they differ and {copy} for a folder that differs.
function commonPlace(paths, copyWord) {
  const split = paths.map(p => p.split("/")),
    names = split.map(p => p.at(-1)),
    level = split.every(p => p.length == split[0].length),
    same = split[0].findIndex((part, i) => i == split[0].length - 1 || split.some(p => p[i] != part || i == p.length - 1)),
    folders = level
      ? split[0].slice(0, -1).map((part, i) => (split.every(p => p[i] == part) ? part : `{${copyWord}}`))
      : split[0].slice(0, same);
  return [...folders, names.every(n => n == names[0]) ? names[0] : "{name}" + commonEnding(names)].join("/");
}

/*
types: [name, path, kind, parents]; members: the types of the group; choice: { role, name, place, parts, others, hides }, when a sign found the
place that chooses; all: every path of the project; repeats: alike classes without a contract, one would join them.
The answer: rows { path, role, note, state, from } of the proposed files.
*/
// app_size_check, app_date_checks: the family is "checks", its members are "size" and "date"; null: no such family
function snakeFamily(names) {
  const words = names.map(name => name.split("_").filter(Boolean)),
    one = word => word.replace(/(ss|x|ch|sh)es$|([^s])s$/, "$1$2"),
    last = words.map(w => w.at(-1));
  if (names.length < 2 || words.some(w => w.length < 2 || one(w.at(-1)) != one(last[0]))) return null;
  let start = 0;
  while (words.every(w => w.length > start + 2 && w[start] == words[0][start])) start++;
  return {
    title: last.find(word => word != one(word)) || last[0],
    short: name => name.split("_").filter(Boolean).slice(start, -1).join("_"),
  };
}
function architectureOf({ types, members, choice, all, copyWord, repeats }) {
  const above = new Map(),
    ancestors = t => {
      if (above.has(t)) return above.get(t);
      const found = new Set();
      above.set(t, found);
      for (const p of types[t][3]) for (const q of [p, ...ancestors(p)]) found.add(q);
      return found;
    },
    isType = p => typeof p == "number",
    start = choice ? choice.parts.filter(isType) : members,
    parents = new Set(start.flatMap(t => [...ancestors(t)])),
    leaves = start.filter(t => !parents.has(t)),
    count = new Map();
  for (const t of leaves) for (const p of ancestors(t)) count.set(p, (count.get(p) || 0) + 1);
  // the contract is the interface they share, else the base class above all others
  const rank = t => ["interface", "abstract"].indexOf(types[t][2]) + 1 || 3,
    contract = [...count]
      .filter(([, n]) => n >= 0.7 * leaves.length)
      .map(([p]) => p)
      .sort((a, b) => rank(a) - rank(b) || ancestors(a).size - ancestors(b).size || a - b)[0],
    withoutContract = contract === undefined;
  // classes that only look alike, such as those that hold data, need no contract
  if (withoutContract && !choice && !repeats) return null;
  let variants = leaves;
  if (!withoutContract && !choice) {
    const heirs = types.map((_, t) => t).filter(t => ancestors(t).has(contract)),
      inner = new Set(heirs.flatMap(t => types[t][3]));
    variants = heirs.filter(t => !inner.has(t));
  }
  const nameOf = t => types[t][0].split(/[.\\]/).at(-1),
    shared = [...new Set(variants.flatMap(t => [...ancestors(t)]))]
      .filter(t => t !== contract && variants.filter(v => ancestors(v).has(t)).length > 1)
      .filter(t => withoutContract || ancestors(t).has(contract)),
    // a function without a name says where it stands, not what file it could have
    unnamed = p => /^anon\d+$/.test(p[0]),
    // the function that keeps the order of the work: the others hand it their steps
    leads = p => choice?.leads && p[0] == choice.name && p[1] == choice.place,
    lead = !!choice && withoutContract && choice.parts.some(p => !isType(p) && leads(p)),
    hidden = choice ? choice.parts.filter(p => !isType(p) && unnamed(p)).length : 0,
    parts = [
      ...variants.map(t => ({ name: nameOf(t), path: types[t][1] })),
      ...(choice ? choice.parts.filter(p => !isType(p) && !unnamed(p) && !leads(p)).map(([name, path]) => ({ name, path })) : []),
    ].filter(p => p.path);
  const paths = [...new Set(parts.map(p => p.path))];
  if (!parts.length && hidden && choice.role) return [{ path: choice.place, role: choice.role, note: choice.name }];
  if (!parts.length || (parts.length < 2 && !choice) || (paths.length == 1 && !choice)) return null;

  const rows = [];
  if (choice?.role) rows.push({ path: choice.place, role: choice.role, note: choice.name });
  const family = withoutContract ? snakeFamily(parts.map(p => p.name)) : null,
    ending = commonEnding(parts.map(p => p.name)),
    // one name alone is no family, and leadersOf, roseOf share a small word, not a contract
    title = family ? family.title : !withoutContract ? nameOf(contract) : (parts.length > 1 || !hidden) && ending.length > 2 ? ending : "",
    // a file of Python is named in small letters, also when a class gives it the name
    fileName = name => (paths[0].endsWith(".py") ? name.replace(/([a-z0-9])([A-Z])/g, "$1_$2").toLowerCase() : name),
    short = name => (family ? family.short(name) : name.replace(/^_+(?=\w)/, ""));
  if (lead) rows.push({ path: choice.place, role: "contract", note: choice.name });
  if (!withoutContract) rows.push({ path: types[contract][1], role: "contract", note: nameOf(contract) });
  for (const t of shared) rows.push({ path: types[t][1], role: "shared", note: nameOf(t) });

  // files at different depths have no common place yet
  const scattered = new Set(paths.map(p => p.split("/").length)).size > 1,
    place = paths.length > 1 ? commonPlace(paths, copyWord) : paths[0].replace(/([^/]+)(\.\w+)$/, "{name}$2"),
    folder = place.slice(0, place.lastIndexOf("/") + 1),
    copies = folder.includes("{"),
    mine = new Set([...paths, ...rows.map(r => r.path)]),
    strangers = all.filter(p => p.startsWith(folder) && !p.slice(folder.length).includes("/") && !mine.has(p) && !/test/i.test(p)),
    // a place full of other files tells nothing apart: then the variants get a folder of their own
    crowded = parts.length + hidden > 1 && !copies && !scattered && (paths.length == 1 || strangers.length * 2 >= paths.length),
    subject = wordsOf((title || choice?.name || "").replace(/^(Abstract|Base)|Interface$/g, "")).filter(w => /\w/.test(w)),
    ownName = /[A-Z]/.test(folder) ? subject.join("") : subject.join("_").replace(/_+/g, "_").replace(/^_|_$/g, "").toLowerCase(),
    // language/ beside language.py: Python would find only one of them
    free = all.some(p => p.startsWith(folder + ownName + ".")) ? ownName + "s" : ownName,
    home = crowded && ownName && folder.split("/").at(-2) != free ? folder + free + "/" : folder;
  // wrappers and links always have a contract: when it is not among the types, a library brings it
  const inLibrary = /^[A-Z]+[a-z]\w*$/.test(choice?.name || "") && !types.some((_, t) => nameOf(t) == choice.name);
  if (withoutContract && title && !lead && !choice?.others && !inLibrary) {
    const top = copies ? folder.slice(0, folder.indexOf("{")) : home,
      suffix = place.slice(place.lastIndexOf("."));
    rows.push({ path: top + title + suffix, role: "contract", note: title, state: "new" });
  }
  // the classes of the same contract that wrap nothing
  if (choice?.others && !withoutContract)
    for (const [t, one] of types.entries())
      if (ancestors(t).has(contract) && one[2] == "class" && !variants.includes(t)) rows.push({ path: one[1], role: "other" });
  const file = path => path.slice(path.lastIndexOf("/") + 1);
  if (copies) rows.push({ path: place, role: "variant", files: paths });
  else if (paths.length == 1 && parts.length + hidden > 1) for (const p of parts) rows.push({ path: home + fileName(short(p.name)) + file(place).replace("{name}", ""), role: "variant", state: "moved", from: p.path });
  else for (const p of paths) rows.push(home == folder ? { path: p, role: "variant" } : { path: home + file(p), role: "variant", state: "moved", from: p });
  if (!copies && !scattered) rows.push({ path: home + file(place), role: "next", state: "new" });
  // a module is one file that hides its functions: a big one becomes several, one for a subject, not one for a function
  if (choice?.hides) 
    return rows.filter(r => r.role == choice.role || r.role == "next").map(r => (r.role == "next" ? { ...r, subject: true } : r));
  return rows;
}
// A pattern with one participant asks for no contract: its files stand well when most of them share a folder.
// The files outside come to that folder; when there is none, all of them get a folder named by the role.
function gatheredFiles(paths, all, role) {
  const folders = new Map();
  for (const path of all) {
    const parts = path.split("/").slice(0, -1);
    for (let i = 1; i <= parts.length; i++) {
      const folder = parts.slice(0, i).join("/") + "/";
      folders.set(folder, (folders.get(folder) || 0) + 1);
    }
  }
  const holding = share => [...folders].filter(([, n]) => n >= share * all.length).map(([folder]) => folder).sort((a, b) => a.length - b.length),
    // src/ holds everything, so it says nothing of the role
    tells = folder => folder.split("/").length > 2 || !all.some(path => path.slice(folder.length).includes("/")),
    // the widest folder that holds nearly all of them, else the closest one that holds the half
    folder = [...holding(0.9), ...holding(0.5).reverse()].find(tells),
    own = all[0].endsWith(".py") ? role.replace(/([a-z0-9])([A-Z])/g, "$1_$2").toLowerCase() : role,
    home = folder ?? (holding(0.9).at(-1) || "") + own + "/";
  return paths.map(path => (path.startsWith(home) ? { path, role: "variant" } : { path: home + path.slice(path.lastIndexOf("/") + 1), role: "variant", state: "moved", from: path }));
}
if (typeof module != "undefined") module.exports = { architectureOf, gatheredFiles, commonEnding, commonPlace };
