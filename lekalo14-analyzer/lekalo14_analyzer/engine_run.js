// The found patterns of a page as text, without a browser: engine_run.js MAP.html [KIND]
const fs = require("fs");
const page = fs.readFileSync(process.argv[2], "utf8");
const DT = JSON.parse(/<script id="logic-data"[^>]*>([\s\S]*?)<\/script>/.exec(page)[1]);
const engine = new Function(fs.readFileSync(__dirname + "/src/engine.js", "utf8") + ";return engine")()(DT);
const out = engine([...DT.sets[DT.own], ...DT.found.flatMap(i => DT.adds[i].set)]);
out.groupPatterns.forEach((p, i) => {
  if (p && !p[5] && (!process.argv[3] || p[1] == process.argv[3])) console.log(p.slice(0, 4).join(" | "), "|", out.groupNames[i]);
});
