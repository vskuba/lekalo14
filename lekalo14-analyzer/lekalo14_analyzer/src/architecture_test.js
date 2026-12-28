// node --test src/architecture_test.js
const test = require("node:test"),
  assert = require("node:assert"),
  { architectureOf, gatheredFiles, commonEnding, commonPlace } = require("./architecture.js");
const short = rows => rows && rows.map(r => [r.role, r.state || "", r.path].join(" ").replace(/  +/g, " "));
const of = (types, more) => short(architectureOf({ types, members: types.map((_, i) => i), all: types.map(t => t[1]), copyWord: "provider", ...more }));

test("a table that takes one: the variants leave a folder they share with other files", () => {
  const types = [
    ["t.Language", "t/language.py", "abstract", []],
    ["t.Classes", "t/classes.py", "class", [0]],
    ["t.Java", "t/java.py", "class", [1]],
    ["t.CSharp", "t/csharp.py", "class", [1]],
    ["t.Rust", "t/rust.py", "class", [0]],
  ];
  const all = [...types.map(t => t[1]), "t/scan.py", "t/nodes.py", "t/rules.py"];
  assert.deepEqual(of(types, { all, choice: { role: "choice", name: "LANGUAGES", place: "t/scan.py", parts: [2, 3, 4] } }), [
    "choice t/scan.py",
    "contract t/language.py",
    "shared t/classes.py",
    "variant moved t/languages/java.py",
    "variant moved t/languages/csharp.py",
    "variant moved t/languages/rust.py",
    "next new t/languages/{name}.py",
  ]);
});
test("a folder of their own stays as it is", () => {
  const types = [["C", "a/ConverterInterface.php", "interface", []], ...["Card", "Token", "Vault"].map(n => [n + "Converter", `a/Converter/${n}Converter.php`, "class", [0]])];
  assert.deepEqual(of(types), [
    "contract a/ConverterInterface.php",
    ...["Card", "Token", "Vault"].map(n => `variant a/Converter/${n}Converter.php`),
    "next new a/Converter/{name}Converter.php",
  ]);
});
test("the same class of many providers gets a contract above them", () => {
  const types = ["A", "B", "C"].map(n => [n + "\\ResponseManager", `p/${n}/Api/ResponseManager.php`, "class", []]);
  assert.deepEqual(of(types, { repeats: true }), ["contract new p/ResponseManager.php", "variant p/{provider}/Api/ResponseManager.php"]);
  assert.equal(of(types), null, "classes that only look alike need none");
});
test("files at different depths: no place is made up for the next one", () => {
  const types = [["I", "x/I.php", "interface", []], ["A", "a/One.php", "class", [0]], ["B", "b/c/Two.php", "class", [0]]];
  assert.deepEqual(of(types), ["contract x/I.php", "variant a/One.php", "variant b/c/Two.php"]);
});
test("a heir outside the circle belongs to the pattern too", () => {
  const types = [["I", "i.py", "interface", []], ["A", "v/a.py", "class", [0]], ["B", "v/b.py", "class", [0]], ["C", "v/c.py", "class", [0]]];
  assert.ok(of(types, { members: [1, 2] }).includes("variant v/c.py"));
});
test("names end by whole words", () => {
  assert.equal(commonEnding(["CardConverter", "TokenConverter"]), "Converter");
  assert.equal(commonEnding(["Boat", "Goat"]), "");
  assert.equal(commonEnding(["ApiClient", "ApiClient"]), "ApiClient");
  assert.equal(commonPlace(["a/X/m.go", "a/Y/m.go"], "folder"), "a/{folder}/m.go");
});
test("one wrapper stays in its place, beside it stands what it wraps", () => {
  const types = [["I", "a/I.php", "interface", []], ["Plain", "a/Plain.php", "class", [0]], ["Safe", "b/Safe.php", "class", [0]]];
  assert.deepEqual(of(types, { members: [2], choice: { others: true, name: "I", place: "b/Safe.php", parts: [2] } }), [
    "contract a/I.php",
    "other a/Plain.php",
    "variant b/Safe.php",
    "next new b/{name}.php",
  ]);
});
test("links of a chain from a library get no contract made up", () => {
  const types = [["OnePlugin", "a/OnePlugin.php", "class", []], ["TwoPlugin", "b/c/TwoPlugin.php", "class", []]];
  assert.deepEqual(of(types, { choice: { others: true, name: "Plugin", place: "a/OnePlugin.php", parts: [0, 1] } }), ["variant a/OnePlugin.php", "variant b/c/TwoPlugin.php"]);
});
test("rules of one long file get a folder and names without what they share", () => {
  const rules = ["_app_debt_losses", "_app_move_loss", "app_files_losses"].map(name => [name, "app/ratchet.py"]);
  assert.deepEqual(of([], { members: [], choice: { role: "choice", name: "check", place: "app/ratchet.py", parts: rules } }), [
    "choice app/ratchet.py",
    "contract new app/losses/losses.py",
    "variant moved app/losses/debt.py",
    "variant moved app/losses/move.py",
    "variant moved app/losses/files.py",
    "next new app/losses/{name}.py",
  ]);
});
test("steps with nothing in common keep their names, the folder is called by the function", () => {
  const steps = ["_conflicts", "_merge_depth", "sort"].map(name => [name, "app/lines.py"]);
  assert.deepEqual(of([], { members: [], choice: { role: "chain", name: "propose_model", place: "app/lines.py", parts: steps } }), [
    "chain app/lines.py",
    "variant moved app/propose_model/conflicts.py",
    "variant moved app/propose_model/merge_depth.py",
    "variant moved app/propose_model/sort.py",
    "next new app/propose_model/{name}.py",
  ]);
});
test("classes of one Python file get files in small letters", () => {
  const types = [["d.Carrier", "s/delivery.py", "abstract", []], ...["Post", "NightCourier", "Pickup"].map(n => ["d." + n, "s/delivery.py", "class", [0]])];
  const rows = of(types, { choice: { role: "choice", name: "CARRIERS", place: "s/delivery.py", parts: [1, 2, 3] } });
  assert.deepEqual(rows.filter(r => r.includes("moved")), ["variant moved s/carrier/post.py", "variant moved s/carrier/night_courier.py", "variant moved s/carrier/pickup.py"]);
});
test("a module of many functions becomes a file for a subject, not a file for a function", () => {
  const inner = ["badge", "chart", "table"].map(name => [name, "app/ui-kit.js"]);
  assert.deepEqual(of([], { members: [], choice: { role: "choice", hides: true, name: "UiKit", place: "app/ui-kit.js", parts: inner } }), [
    "choice app/ui-kit.js",
    "next new app/ui_kit/{name}.js",
  ]);
});
test("a function without a name gets no file, and a small shared word is no contract", () => {
  const find = (role, ...names) => of([], { members: [], choice: { role, name: "LISTENERS", place: "app/a.js", parts: names.map(name => [name, "app/a.js"]) } });
  assert.deepEqual(find("choice", "remember", "anon12"), ["choice app/a.js", "variant moved app/listeners/remember.js", "next new app/listeners/{name}.js"]);
  assert.deepEqual(find("choice", "anon7", "anon12"), ["choice app/a.js"]);
  assert.deepEqual(find("choice", "roseOf", "leadersOf"), ["choice app/a.js", "variant moved app/listeners/roseOf.js", "variant moved app/listeners/leadersOf.js", "next new app/listeners/{name}.js"]);
});
test("the function that keeps the order of the steps is the contract, the files that hand it their steps are the variants", () => {
  const parts = [["run_round", "app/round.py"], ["_work", "app/mail_round.py"], ["mail_run", "app/mail_round.py"], ["_work", "app/bill_round.py"], ["_work", "app/tax_round.py"]],
    of3 = leads => of([], { members: [], choice: { leads, name: "run_round", place: "app/round.py", parts } });
  assert.equal(of3(true)[0], "contract app/round.py");
  assert.deepEqual(of3(true).filter(r => r.startsWith("variant")).length, 3);
  assert.ok(!of3(true).some(r => r.startsWith("variant") && r.endsWith("/round.py")));
  assert.ok(!of3(false).includes("contract app/round.py"));
});
test("a contract that lives in a library is not proposed as a new file", () => {
  const types = ["Day", "Night", "Sale"].map(n => [n + "Price", `src/Price/${n}Price.php`, "class", []]),
    of3 = name => of(types, { choice: { role: "choice", name, place: "src/Shop.php", parts: [0, 1, 2] } });
  assert.ok(!of3("PriceInterface").some(r => r.startsWith("contract")));
  assert.ok(of3("PRICES").includes("contract new src/Price/Price.php"), of3("PRICES").join());
});
test("files of one role stand well in a common folder, a stranger comes to it, without one they get a folder", () => {
  const moves = (all, paths = all) => gatheredFiles(paths, all, "PageController").filter(r => r.state).map(r => `${r.from} > ${r.path}`),
    good = ["src/Controller/A.php", "src/Controller/Admin/B.php", "src/Controller/C.php"];
  assert.deepEqual(moves(good), []);
  assert.deepEqual(moves([...good, "src/Shop/D.php"]), ["src/Shop/D.php > src/Controller/D.php"]);
  assert.deepEqual(moves([...good, "src/Shop/D.php"], good), [], "the circle holds only the good ones");
  assert.deepEqual(moves(["src/shop/a.py", "src/mail/b.py", "src/bill/c.py"])[0], "src/shop/a.py > src/page_controller/a.py");
  assert.deepEqual(moves(["src/a.py", "src/b.py"]), [], "a project of one folder");
  assert.deepEqual(moves(["src/web/site.py", ...["a", "b", "c", "d"].map(name => `src/web/shop/${name}.py`)]), [], "a file of the common folder stays there");
});
