// node --test src/analyzer_test.js
const test = require("node:test"),
  assert = require("node:assert"),
  fs = require("fs"),
  path = require("path");
const source = fs.readFileSync(path.join(__dirname, "analyzer.js"), "utf8");

function choiceOf() {
  const start = source.indexOf("const choiceOf = sign =>"),
    end = source.indexOf("\n  // { path: role }", start);
  assert.ok(start >= 0 && end > start, "choiceOf is in analyzer.js");
  const DT = {
    pw: {
      strategy: { choice: "Context", contract: "Strategy", shared: "Strategy", variant: "ConcreteStrategy" },
      state: { choice: "Context", contract: "State", shared: "State", variant: "ConcreteState" },
      prototype: { choice: "Client", contract: "Prototype", shared: "Prototype", variant: "ConcretePrototype" },
      factory_method: { caller: "Creator", contract: "Creator", shared: "Creator", variant: "ConcreteCreator" },
      pipes_and_filters: { chain: "Pipe", contract: "Filter", shared: "Filter", variant: "Filter" },
      specification: { contract: "Specification", variant: "Specification" },
      decorator: { contract: "Component", shared: "Decorator", variant: "ConcreteDecorator", other: "ConcreteComponent" },
    },
  };
  return eval(source.slice(start, end) + "; choiceOf");
}

test("the chooser's role comes from the pattern dictionary, no invented role", () => {
  const of = choiceOf();
  const sign = kind => [kind, "TABLE", "src/choice.js", 12, 3, [], [["one", "src/parts.js"]]];
  assert.equal(of(sign("strategy")).role, "choice");
  assert.equal(of(sign("state")).role, "choice");
  assert.equal(of(sign("prototype")).role, "choice");
  assert.equal(of(sign("factory_method")).role, "caller");
  assert.equal(of(sign("pipes_and_filters")).role, "chain");
  assert.equal(of(sign("specification")).role, undefined);
  assert.equal(of(sign("decorator")).role, undefined);
  assert.equal(of(null), null);
});

test("the file that makes the choice stands in the Files list once, with its role", () => {
  const at = (needle, from) => source.indexOf(needle, from);
  const under = at("function filesUnder", 0);
  assert.ok(at("found.set(sign[2]", under) > under, "the choice file is added");
  assert.ok(at("!found.has(sign[2])", under) > under, "no duplicate row when the file is already there");
  assert.ok(at("choiceOf(sign)?.role", under) > under, "only finds with a chooser role add it");
  const roles = at("function rolesToday", 0);
  assert.ok(at("words[choice.role]", roles) > roles, "the role comes from the same dictionary");
  assert.ok(at("!roles.has(choice.place)", roles) > roles, "the first role of the file stays");
});

test("Made of does not draw a second line when it repeats the title", () => {
  const madeOf = source.indexOf('analyzerText.madeOf');
  assert.ok(madeOf >= 0, "Made of is in analyzer.js");
  assert.ok(source.indexOf('z.d === z.t', madeOf) > madeOf, "the description is drawn only when it differs from the title");
});
