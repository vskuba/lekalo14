/*
The data block DT is written by export.py; its field names are part of that contract.

| field | meaning |
| --- | --- |
| cat | criteria catalog; each entry is [id, name, group, description, languages, add-ons] |
| langs | language id -> display name |
| sets | language id -> the ready set of criterion ids |
| adds | add-on id -> { lang, title, set: [criterion ids] } |
| found | add-on ids found in this project |
| own | language id of the analysed project |
| dim | number of dimensions of a method vector and a criterion vector |
| sb | scale that turns the int8 bytes of a method vector into real values |
| B | base64 of the int8 bytes of all method vectors, dim values per method |
| P | criterion vectors, dim values per criterion index |
| cls | classes; each entry is [name, file index, provider index, isInterface, isNew, contract indexes, criterion hits, repeated name, base contract, display name, uses] |
| ct | contracts; each entry is [name, implementers, criterion hits, display name, key] |
| prov | provider names |
| files | file paths |
| ob | object words that the methods mention |
| m | methods; each entry is [class index, name, title, object indexes] |
| h | actions; each entry is [method index, criterion index, line, code] |
| pj | pattern rules and their visible texts: share, near, files, single, composite, repeat |
| fg | what the signs of the language found; each entry is [kind, name, file, line, parts, [[method index, part indexes]]] |
| pw | words of a pattern for its files: kind to [contract, variant] |
| tp | classes for the proposed files of a found pattern; each entry is [name, file index or path, kind, parents]; the first ones are those of cls |
| r | pattern kind -> description |
| lk | what .lekalo14 describes: g, the patterns [name, description, parent, kind, copies]; c, the pattern of every class or -1; w, the word in braces that tells the copies apart |
*/
const analyzerText = {
  pluralSuffix: "s",
  readySets: "Languages of the project",
  addonsGroup: "Add-ons of the language",
  criteriaLogic: "Criteria of logic",
  criteriaPatterns: "Criteria of patterns",
  found: "Found",
  find: "find",
  more: "more",
  everyLanguage: "every language",
  webFrameworks: "web frameworks",
  assemble: "Assemble",
  assembleHow: "Paste it in a terminal and press Enter, then reload the page.",
  assembleWait: "Paste it in a terminal and press Enter. This page renews itself when the map is ready.",
  assembleCopy: "This page is a copy. The command writes {map}, open that file.",
  copied: "The command is copied",
  copyIt: "Copy this command",
  slider: "How far the logic is joined",
  curve: "The part of the logic under design patterns at every level",
  circles: "Circles: the logic of the project at the chosen level",
  counting: "Counting",
  back: "Back to all circles",
  except: "except",
  insideOpen: " inside “",
  insideClose: "”",
  wholeProject: "The whole project",
  stageActions: "Every dot is one small action in the code",
  stageGather: "Actions gather into methods",
  stageMethods: "Every dot is one method",
  stageFiles: "Alike methods of different files join",
  stageTasks: "Single tasks come out",
  stageAreas: "Areas of logic come out",
  stageGrow: "Areas grow into large parts",
  stageWhole: "The whole project is one logic",
  piece: "piece",
  pattern: "pattern",
  inside: " inside",
  ofLogic: " of logic",
  cover: "cover",
  ofTheLogic: "of the logic.",
  patternCover: "pattern</b> cover",
  patternCovers: "pattern</b> covers",
  inPattern: "Found by the analyzer",
  partInStripes: "In stripes: only a part of the pattern",
  described: "Your design patterns",
  describedFiles: "Your patterns",
  yourDesignPattern: "Your design pattern",
  yourPattern: "Your pattern",
  copies: "copy|copies",
  looksLike: "The analyzer sees here: ",
  patternWord: "pattern",
  askGoogle: "Search Google for this pattern",
  score: "Architecture",
  scoreOf: " of 30",
  scoreTitle: "Why so many points",
  scoreNote:
    "Ten rules, three points each. Three points: nothing breaks the rule. Two: up to 10 % of the code breaks it. One: less than half. None: half or more.",
  scorePoints: 3,
  scoreLike: " and ",
  scoreSameFile: ", twice in the file,",
  scoreKept: "Kept everywhere",
  scoreNothing: "Nothing here to check",
  scoreBest: "Nothing to improve.",
  scoreDo: "To do: ",
  scoreRules: {
    repeat: {
      name: "Repeated logic has one pattern",
      fact: (d, say) => `${d.percent} % of the repeated logic has neither a common interface nor a base class`,
      todo: "give these groups one interface or base class",
      short: "give repeated code one interface",
      unit: (n, say) => say.count(n, "action"),
    },
    own: {
      name: "The code keeps its own patterns",
      fact: (d, say) =>
        d.all
          ? `${say.number(d.bad)} of ${say.number(d.all)} described files break their pattern or are missing`
          : "no pattern describes a kind of file yet",
      todo: d =>
        d.all
          ? "correct or add these files, the page Errors names every one"
          : "say in .lekalo14/patterns.yaml what the kinds of files are and what each must hold",
      short: d => (d.all ? "correct the errors of the patterns" : "describe the kinds of files"),
      unit: (n, say) => (n ? say.count(n, "error") : "missing"),
    },
    apart: {
      name: "Copies of a pattern do not use each other",
      fact: (d, say) => `${say.number(d.bad)} of ${say.number(d.all)} files in the copies use another copy`,
      todo: "move what two copies share into a place that belongs to none of them",
      short: "part the copies of a pattern",
      unit: (n, say) => (n > 1 ? `uses ${n} other copies` : "is used"),
    },
    copied: {
      name: "No piece of code is copied",
      fact: (d, say) =>
        `${d.percent} % of the code repeats another place word for word, 70 words or more in a row, in ${say.count(d.bad, "file")}`,
      todo: "keep one copy of the piece and use it from both places",
      short: "remove copied code",
      unit: (n, say) => `${n} lines alike`,
    },
    circles: {
      name: "No files use each other in a circle",
      fact: (d, say) => `${say.number(d.bad)} of ${say.number(d.all)} files stand in circles`,
      todo: "move what the files of a circle share into one more file",
      short: "break the circles of files",
      unit: (n, say) => `circle of ${n} files`,
    },
    uses: {
      name: "No file uses more than 13 others",
      fact: (d, say) => `${say.number(d.bad)} of ${say.number(d.all)} files use more`,
      todo: "divide the work of these files, so that each needs fewer others",
      short: "divide files that use too many others",
      unit: (n, say) => `uses ${n} files`,
    },
    levels: {
      name: "No class stands deeper than 6 levels",
      fact: (d, say) => `${say.number(d.bad)} of ${say.number(d.all)} classes stand deeper`,
      todo: "hand the shared work to these classes instead of one more parent",
      short: "shorten the lines of parents",
      unit: (n, say) => `${n} levels`,
    },
    ways: {
      name: "No function has more than 10 ways through it",
      fact: (d, say) =>
        `${say.number(d.bad)} of ${say.number(d.all)} functions have more, they hold ${d.percent} % of the actions`,
      todo: "move the branches of these functions into smaller functions",
      short: "split complex functions",
      unit: (n, say) => `${n} ways`,
    },
    parameters: {
      name: "No function takes more than 10 values",
      fact: (d, say) => `${say.number(d.bad)} of ${say.number(d.all)} functions take more`,
      todo: "join the values that travel together into one object",
      short: "shorten the lists of values",
      unit: (n, say) => `${n} values`,
    },
    lines: {
      name: "A long file does one job",
      fact: (d, say) =>
        `${say.count(d.bad, "file")} longer than 1,000 lines with parts that do not use each other, ${d.percent} % of the code`,
      todo: "move every part of these files into a file of its own",
      short: "split files with several jobs",
      unit: (n, say) => `${n} separate parts`,
    },
  },
  repeatedNoPattern: "Repeated, no pattern",
  shareOf: (percent, part, whole, project) =>
    `${percent} % of ${project ? "the project" : "this circle"}: ${part} of ${whole} actions. It is the size, not how sure the find is.`,
  partsShare: (kind, here, all) =>
    !here
      ? `Here is the place that uses the parts of the ${kind} pattern`
      : all == 1
        ? `The whole ${kind} pattern is here`
        : `${here} of ${all} parts of the ${kind} pattern are here`,
  pieceShare: kind => `A piece of one function of the ${kind} pattern is here`,
  noneHere: "Nothing of this colour here.",
  exactSign: "Exact sign: ",
  byLikeness: "By likeness: ",
  statusHints: {
    3: "Code of the design patterns described in .lekalo14.",
    4: "Code of the files your patterns describe, no design pattern holds it.",
    0: "Functions of the patterns the analyzer found, none of them is described yet.",
    1: "Alike logic in several places, without a common interface or base class.",
    2: "Code that belongs to no pattern and repeats nowhere.",
  },
  outsidePatterns: "Outside patterns",
  actionsInOrder: "Actions in their order",
  line: "line",
  actionsInside: "Actions inside",
  madeOf: "Made of",
  filesTree: "Files",
  noCode: "No code inside, so there is no logic to draw.",
  action: "action",
  method: "method",
  file: "file",
  noPatternYet: "No pattern yet",
  patternsInside: "Patterns inside",
  oneInside: share => `The pattern takes ${share} % of this circle, the rest is other logic.`,
  manyInside: share => `They take ${share} % of this circle, the rest is other logic.`,
  noSharedContract: "These files share no contract, no pattern matches.",
  furtherOnSlider: " Further on the slider this logic joins ",
  now: "Now",
  proposed: "Proposed",
  filesNow: "Files now",
  filesProposed: "Files proposed",
  proposedHint: "An approximate layout",
  standWell: "The files already stand well",
  nextOne: "the next one",
  nextSubject: "one for each subject",
  isNew: "new",
  moved: "moved",
  notDescribed: "Found by the analyzer, not in your .lekalo14 yet",
  partOf: "Part of ",
  partOfDesign: "Part of your design pattern",
  partOfPattern: "Part of your pattern",
  belongs: share => `${share} % of this logic belongs to it.`,
  partHere: (name, here, all) => `${name}: ${here} of its ${all} parts are here${here < all ? ", the rest are in other circles" : ""}.`,
  pieceHere: name => `${name}: only a piece of one of its functions is here, the rest is in other circles.`,
  showWholePattern: "Show the whole pattern",
  canBecome: "Can become: ",
  differs: "Differs: ",
  missing: "Missing: ",
  addonsPrefix: "Add-ons: ",
  inEveryLanguage: "In every language",
  inPrefix: "In ",
  onSuffix: " on",
  ownSetFrom: "own set, from ",
  notMet: "Not met in this project",
  foundInProject: "Found in this project",
  addCriteriaOf: "Add the criteria of ",
  noAddonsFor: "No add-ons for ",
  yet: " yet",
  backToReadySet: "back to the ready set",
  noFilesOf: "The project has no {language} files",
  patternShareStart: "A circle takes the name of a pattern when ",
  patternShareMiddle: " % of its classes meet the criterion. From ",
  patternShareEnd: " % the name has a question mark.",
  known: "The base knows {p} by {c}.",
  differentPattern: "different pattern",
  patternsOfClasses: "Patterns made of classes",
  patternsMadeOfPatterns: "Patterns made of patterns",
  almostNoLogicTitle: "This set finds almost no logic.",
  almostNoLogicBody: "The project has none of these criteria, the drawing stays as it was.",
  emptySetTitle: "The set is empty.",
  emptySetBody: "Switch on at least one criterion.",
  noteActions: "Actions ",
  noteInPatterns: ", in patterns ",
};

function analyzer(root, DT, options) {
  // facts
  root.innerHTML = `
<section class="lab">
<h1>
</h1>
<div class="langs" id="langs" role="group" aria-label="${analyzerText.readySets}">
</div>
<div class="adds" id="adds" role="group" aria-label="${analyzerText.addonsGroup}">
</div>
<div class="tabs2" id="tabs" role="tablist">
<button role="tab" data-t="found" aria-selected="false" hidden>${analyzerText.found}</button>
<button role="tab" data-t="logic" aria-selected="true">${analyzerText.criteriaLogic}</button>
<button role="tab" data-t="pats" aria-selected="false">${analyzerText.criteriaPatterns}</button>
</div>
<div id="found" hidden>
</div>
<div id="logic">
<div class="zall">
<span>
<span class="g g-all">
</span>${analyzerText.everyLanguage}</span>
<span>
<span class="g g-web">
</span>${analyzerText.webFrameworks}</span>
</div>
<div id="list">
</div>
</div>
<div id="pats" hidden>
</div>
</section>
<header>
<div id="top">
<div id="stage" aria-live="polite">
</div>
<div id="note" aria-live="polite">
</div>
</div>
<div class="ctl">
<div id="run" hidden>
<button id="assemble" aria-expanded="false" aria-controls="run-how">
<svg viewBox="0 0 24 24" aria-hidden="true">
<circle class="whole" cx="12" cy="12" r="4.6"/>
<circle cx="4" cy="5" r="2.4"/>
<circle cx="20" cy="5" r="2.4"/>
<circle cx="4" cy="19" r="2.4"/>
<circle cx="20" cy="19" r="2.4"/>
<path class="done-mark" d="M4.5 12.5l5 5 10-11"/>
</svg>
<span>${analyzerText.assemble}</span>
</button>
<div id="run-how" role="status" hidden>
<p><b></b><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4.5 12.5l5 5 10-11"/></svg></p>
<code></code>
<span></span>
</div>
</div>
<div class="sl">
<input id="z" type="range" min="0" max="100" step="0.5" value="33" aria-label="${analyzerText.slider}">
<svg id="cu" viewBox="0 0 100 40" preserveAspectRatio="none" role="img" aria-label="${analyzerText.curve}">
</svg>
</div>
<div id="pc">
</div>
</div>
<div class="zkey" id="legend">
</div>
<div id="score" hidden>
</div>
</header>
<div id="box">
<canvas id="c" tabindex="-1" role="img" aria-label="${analyzerText.circles}">
</canvas>
<aside id="a">
</aside>
<div id="hint" role="tooltip" hidden>
</div>
<div id="wait" hidden role="status" aria-label="${analyzerText.counting}">
<i>
</i>
</div>
</div>
`;
  let model = {
    methods: [],
    groupNames: [],
    groupPatterns: [],
    groupCoverage: [],
    methodTreeEnd: 0,
    actions: [],
  };
  const element = i => root.querySelector("#" + i),
    escapeHtml = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]),
    formatNumber = n => n.toLocaleString("en-US");
  const plural = (n, a, b) => formatNumber(n) + " " + (n == 1 ? a : b || a + analyzerText.pluralSuffix);
  model.criteria = DT.cat.map(c => [c[1], c[3]]);
  model.patternDescriptions = DT.r;
  model.patternCatalog = DT.pj.single
    .map(r => [r.kind, r.say, 0])
    .concat(
      (DT.pj.signs || []).map(r => [r.kind, r.say, 0]),
      DT.pj.composite.map(r => [r.kind, r.say, 1]),
    );
  const criteria = DT.cat,
    criterionIndex = Object.fromEntries(criteria.map((c, i) => [c[0], i])),
    hitCounts = new Array(criteria.length).fill(0);
  for (const x of DT.h) hitCounts[x[1]]++;
  // this page is the code of one language; the other languages of the project have pages of their own
  const language = DT.own,
    languages = options.languages || { [language]: { files: DT.files.length } },
    fullSet = a => [...new Set([...DT.sets[language], ...a.flatMap(i => DT.adds[i].set)])],
    chosenAt = "lekalo14-map-logic-" + language,
    sliderAt = "lekalo14-map-slider-" + language;
  let addons = DT.found.slice(),
    criterionSet = fullSet(addons),
    previousSummary = null,
    jobId = 0,
    foundGroups = [],
    foundFlat = [],
    foundKinds = new Set(),
    foundDefaulted = false,
    marked = new Set(),
    markedFind = -1,
    pointedFinds = [],
    pointed = new Set(),
    methodActionsByPosition = new Map(),
    wholeFinds = new Map();
  try {
    const s = JSON.parse(localStorage.getItem(chosenAt));
    if (s && Array.isArray(s.set)) {
      const q = s.set.filter(i => i in criterionIndex);
      if (q.length) {
        criterionSet = q;
        addons = (s.adds || []).filter(i => DT.adds[i] && DT.adds[i].lang == language);
      }
    }
  } catch {}
  try {
    // the slider keeps its place when the page is loaded again after a build
    const place = sessionStorage.getItem(sliderAt);
    if (place) element("z").value = place;
    addEventListener("pagehide", () => sessionStorage.setItem(sliderAt, element("z").value));
  } catch {}
  const isReadySet = () => {
    const d = fullSet(addons);
    return d.length == criterionSet.length && d.every(i => criterionSet.includes(i));
  };

  // circles (places and collisions)
  let actionCount = 1,
    nodeCount = 1,
    left = [],
    right = [],
    parentOf = [],
    weight = [],
    homeX = [],
    homeY = [],
    statusCounts = [[], [], [], [], []],
    curve = [];
  function bootModel(result) {
    readColors();
    Object.assign(model, result);
    actionCount = model.actions.length;
    nodeCount = 2 * actionCount - 1;
    const I = () => new Int32Array(nodeCount);
    left = I().fill(-1);
    right = I().fill(-1);
    parentOf = I().fill(-1);
    weight = I();
    homeX = new Float32Array(nodeCount);
    homeY = new Float32Array(nodeCount);
    statusCounts = [I(), I(), I(), I(), I()];
    for (let i = 0; i < actionCount; i++) {
      weight[i] = 1;
      statusCounts[model.methods[model.actions[i][0]][4]][i] = 1;
    }
    model.merges.forEach(([a, b], j) => {
      const n = actionCount + j;
      left[n] = a;
      right[n] = b;
      parentOf[a] = parentOf[b] = n;
      weight[n] = weight[a] + weight[b];
      for (const s of statusCounts) s[n] = s[a] + s[b];
    });
    wholeFinds = findsInOneMethod();
    // the patterns to be seen in every group: its own one, or those inside it
    const seen = I(),
      covered = I();
    for (let n = actionCount; n < nodeCount; n++) {
      const own = hasPattern(n);
      seen[n] = own ? 1 : seen[left[n]] + seen[right[n]];
      covered[n] = own ? coverageOf(n) : covered[left[n]] + covered[right[n]];
    }
    curve = [];
    for (let p = 0; p <= 100; p++) {
      let c = 0,
        s = 0;
      for (const n of activeNodes(piecesAt(p))) {
        c += seen[n];
        s += covered[n];
      }
      curve.push([c, Math.round((100 * s) / actionCount)]);
    }
    element("cu").innerHTML = `<path d="M0 40 ${curve.map((c, i) => `L${i} ${40 - c[1] * 0.4}`).join(" ")} L100 40Z"/>`;
    selected = hovered = pinned = -1;
    pointedFinds = [];
    pointed = new Set();
    flight = flightTarget = 0;
    previousLevel = null;
    marked = new Set();
    markedFind = -1;
    methodActionsByPosition = new Map();
    for (let i = 0; i < actionCount; i++) {
      const pos = model.actions[i][0];
      if (!methodActionsByPosition.has(pos)) methodActionsByPosition.set(pos, []);
      methodActionsByPosition.get(pos).push(i);
    }
    circles = new Map();
    nestedCache = new Map();
    pieceCount = piecesAt(+element("z").value);
    if (width) {
      fitAndRememberSize();
      setPieces(pieceCount);
      for (let i = 0; i < (pieceCount > 1500 ? 14 : 60); i++) relaxCircles(1);
      heat = 1;
    }
    renderFound();
    updateLevelAndDraw();
  }
  const patternOfNode = n => (n < model.methodTreeEnd ? wholeFinds.get(n) || null : model.groupPatterns[n - model.methodTreeEnd]),
    coverageOf = n => (n < model.methodTreeEnd ? (wholeFinds.has(n) ? weight[n] : 0) : model.groupCoverage[n - model.methodTreeEnd] || 0),
    hasPattern = n => {
      const q = patternOfNode(n);
      return q && (q[0] == 1 || q[0] == 4);
    },
    patternName = k =>
      k
        .split("_")
        .map(s => (s == "of" || s == "and" ? s : s.charAt(0).toUpperCase() + s.slice(1)))
        .join(" "),
    // a pattern described in .lekalo14 goes by its own name, a found one by the name of its kind
    isDescribed = n => !!(patternOfNode(n) || [])[5],
    describedStatus = n => (isDescribed(n) ? (patternOfNode(n)[6] ? 3 : 4) : 0),
    patternTitle = n => (isDescribed(n) ? nodeInfo(n).t : patternName(patternOfNode(n)[1]));
  const groupOfNode = j => model.groupNames[j - model.methodTreeEnd];
  const methodOfNode = n => {
    while (n >= actionCount) n = left[n];
    return model.actions[n][0];
  };
  const actionsIn = n => {
    const o = [],
      s = [n];
    while (s.length) {
      const q = s.pop();
      q < actionCount ? o.push(q) : s.push(right[q], left[q]);
    }
    return o;
  };
  function nodeInfo(node) {
    if (node < actionCount) {
      const h = model.actions[node],
        m = model.methods[h[0]],
        c = model.criteria[h[1]];
      return { t: c[0], d: c[0] + analyzerText.insideOpen + m[5] + analyzerText.insideClose };
    }
    if (node < model.methodTreeEnd) {
      const m = model.methods[methodOfNode(node)];
      return { t: m[6] || m[5], d: m[5], part: weight[node] < model.methodWeights[methodOfNode(node)] };
    }
    const g = groupOfNode(node);
    return { t: node == nodeCount - 1 ? analyzerText.wholeProject : g[0], d: g[1] };
  }
  // home of every group: a nested split of the unit field, so a group always stands where its parts stood
  const layoutNodes = (w, h) => {
    const s = [[nodeCount - 1, 0, 0, w, h]];
    while (s.length) {
      const [n, x, y, a, b] = s.pop();
      homeX[n] = x + a / 2;
      homeY[n] = y + b / 2;
      if (n < actionCount) continue;
      const f = weight[left[n]] / weight[n];
      a > b
        ? s.push([left[n], x, y, a * f, b], [right[n], x + a * f, y, a * (1 - f), b])
        : s.push([left[n], x, y, a, b * f], [right[n], x, y + b * f, a, b * (1 - f)]);
    }
  };
  let width = 0,
    height = 0,
    pixelRatio = 1,
    scale = 1,
    circles = new Map(),
    pieceCount = 1,
    selected = -1,
    hovered = -1,
    heat = 0,
    frameRequest = 0;
  const radiusOf = n => scale * Math.sqrt(weight[n]);
  const piecesAt = p => Math.max(1, Math.round(Math.pow(actionCount, 1 - p / 100)));
  // the smallest slider value on the 0.001 grid whose cut reaches k pieces: the cut where a
  // circle first appears, so a circle opened from the list is drawn, not nested inside another
  function sliderForPieces(k) {
    let lo = 0,
      hi = 100;
    if (piecesAt(lo) <= k) return lo;
    if (piecesAt(hi) > k) return hi;
    while (hi - lo > 0.001) {
      const mid = (lo + hi) / 2;
      if (piecesAt(mid) > k) lo = mid;
      else hi = mid;
    }
    return Math.ceil(hi * 1000) / 1000;
  }
  function activeNodes(k) {
    const o = [],
      lim = nodeCount - 1 - (k - 1);
    /* the last k-1 merges are not done yet */ for (let n = 0; n <= lim; n++) if (parentOf[n] < 0 || parentOf[n] > lim) o.push(n);
    return o;
  }
  function setPieces(nextPieces) {
    pieceCount = nextPieces;
    const old = withNested(circles);
    circles = new Map();
    for (const node of activeNodes(pieceCount)) {
      let circle = old.get(node);
      if (circle && circle.nested) circle = { x: circle.x, y: circle.y, r: circle.r };
      if (!circle) {
        let u = node;
        while (u >= 0 && !old.has(u)) u = parentOf[u];
        if (u >= 0) {
          const e = old.get(u);
          circle = {
            x: e.x + (homeX[node] - homeX[u]) * 0.25,
            y: e.y + (homeY[node] - homeY[u]) * 0.25,
            r: radiusOf(node) * 0.6,
          };
        } else {
          let sumX = 0,
            sumY = 0,
            sumWeight = 0;
          const s = [node];
          while (s.length) {
            const v = s.pop(),
              e = old.get(v);
            if (e) {
              sumX += e.x * weight[v];
              sumY += e.y * weight[v];
              sumWeight += weight[v];
            } else if (v >= actionCount) s.push(left[v], right[v]);
          }
          circle = sumWeight
            ? { x: sumX / sumWeight, y: sumY / sumWeight, r: radiusOf(node) * 0.72 }
            : { x: homeX[node], y: homeY[node], r: radiusOf(node) };
        }
      }
      if (!circle.inner) startNested(node, circle, old);
      circles.set(node, circle);
    }
    const near = q => {
      let u = q;
      while (u >= 0 && !circles.has(u)) u = parentOf[u];
      if (u < 0) {
        u = q;
        while (!circles.has(u)) u = left[u];
      }
      return u;
    };
    if (selected >= 0) selected = near(selected);
    if (pinned >= 0 && flight) pinned = near(pinned);
    heat = reducedMotion ? 0 : 1;
    if (reducedMotion) for (let i = 0; i < 90; i++) relaxCircles(1);
    requestDraw();
  }
  function relaxCircles(amount) {
    const entries = [...circles],
      count = entries.length,
      mr = entries.reduce((m, [i]) => Math.max(m, radiusOf(i)), 0);
    for (const [i, d] of entries) {
      const t = radiusOf(i);
      d.r += (t - d.r) * 0.22;
      d.x += (homeX[i] - d.x) * 0.06 * amount;
      d.y += (homeY[i] - d.y) * 0.06 * amount;
      for (const v of d.inner) for (const axis of ["x", "y", "r"]) v[axis] += (v.seat[axis] - v[axis]) * 0.12;
    }
    if (count <= 300) {
      for (let it = 0; it < 14; it++) {
        for (let a = 0; a < count; a++)
          for (let b = a + 1; b < count; b++) {
            const [i, circle] = entries[a],
              [j, other] = entries[b];
            let dx = other.x - circle.x,
              dy = other.y - circle.y;
            const m = circle.r + other.r + (count > 100 ? 1.5 : 4);
            if (Math.abs(dx) >= m || Math.abs(dy) >= m) continue;
            const z = Math.hypot(dx, dy) || 0.01;
            if (z < m) {
              const o = (m - z) / z,
                f = weight[i] / (weight[i] + weight[j]);
              /* a small turn frees circles standing in one column */ const tx = dx * o - dy * o * 0.25,
                ty = dy * o + dx * o * 0.25;
              other.x += tx * f;
              other.y += ty * f;
              circle.x -= tx * (1 - f);
              circle.y -= ty * (1 - f);
            }
          }
        for (const [, d] of entries) {
          d.x = Math.min(width - d.r - 2, Math.max(d.r + 2, d.x));
          d.y = Math.min(height - d.r - 2, Math.max(d.r + 2, d.y));
        }
      }
      return;
    }
    const its = count > 1500 ? 2 : 4,
      cs = Math.max(4, count > 200 ? scale * Math.sqrt(actionCount / count) * 2.4 : mr * 2);
    for (let it = 0; it < its; it++) {
      const buckets = new Map(),
        key = (a, b) => a * 4096 + b;
      for (const e of entries) {
        const c = key((e[1].x / cs) | 0, (e[1].y / cs) | 0);
        (buckets.get(c) || buckets.set(c, []).get(c)).push(e);
      }
      for (const [nodeId, circle] of entries) {
        const rg = Math.ceil((circle.r + (count > 200 ? Math.min(mr, circle.r * 1.0 + cs) : mr)) / cs),
          cx = (circle.x / cs) | 0,
          cy = (circle.y / cs) | 0;
        for (let a = cx - rg; a <= cx + rg; a++)
          for (let b = cy - rg; b <= cy + rg; b++) {
            const c = buckets.get(key(a, b));
            if (c)
              for (const [otherId, other] of c) {
                if (otherId <= nodeId && other.r >= circle.r)
                  if (otherId == nodeId || (other.r == circle.r && otherId < nodeId)) continue;
                if (other.r > circle.r) continue;
                let dx = other.x - circle.x,
                  dy = other.y - circle.y,
                  z = dx * dx + dy * dy,
                  m = circle.r + other.r + (count > 1500 ? 0.35 : count > 100 ? 1.5 : 4);
                if (z < m * m) {
                  z = Math.sqrt(z) || 0.01;
                  const o = ((m - z) / z) * 0.5,
                    f = weight[nodeId] / (weight[nodeId] + weight[otherId]);
                  dx *= o * 1.6;
                  dy *= o * 1.6;
                  other.x += dx * f;
                  other.y += dy * f;
                  circle.x -= dx * (1 - f);
                  circle.y -= dy * (1 - f);
                }
              }
          }
        circle.x = Math.min(width - circle.r - 2, Math.max(circle.r + 2, circle.x));
        circle.y = Math.min(height - circle.r - 2, Math.max(circle.r + 2, circle.y));
      }
    }
  }

  // patterns inside a pattern: circles within a circle
  let nestedCache = new Map();
  const shellRadius = 66,
    nestedLimit = 30,
    insideLimit = 14;
  // a group that repeats a pattern without its contract is shown inside too, with a question mark
  const isAlike = n => (patternOfNode(n) || [])[0] == 3;
  // the largest patterns below a group; a row of equal patterns is no pattern of its own, so its parts are taken
  function patternsBelow(node) {
    const own = patternOfNode(node),
      found = [],
      stack = [left[node], right[node]];
    while (stack.length) {
      const v = stack.pop();
      if (v < model.methodTreeEnd && !wholeFinds.has(v)) continue;
      const q = patternOfNode(v),
        row = q && !q[5] && q[0] == 4 && ((own && own[1] == q[1]) || q[4].every(b => patternOfNode(b)[1] == q[1]));
      if ((hasPattern(v) || isAlike(v)) && !row) found.push(v);
      else stack.push(left[v], right[v]);
    }
    return found.sort((a, b) => weight[b] - weight[a] || a - b);
  }
  // seats of the inner circles for a shell of radius 1: each next circle touches two others, as near the centre as it can
  function packCircles(radii) {
    const placed = [];
    for (const r of radii) {
      let best = placed.length ? null : { x: 0, y: 0 };
      if (placed.length == 1) best = { x: placed[0].r + r, y: 0 };
      for (let a = 0; a < placed.length; a++)
        for (let b = 0; b < placed.length; b++) {
          if (a == b) continue;
          const A = placed[a],
            B = placed[b],
            d = Math.hypot(B.x - A.x, B.y - A.y),
            ra = A.r + r,
            rb = B.r + r;
          if (d > ra + rb) continue;
          const along = (ra * ra - rb * rb + d * d) / (2 * d),
            aside = Math.sqrt(Math.max(0, ra * ra - along * along)),
            x = A.x + (along * (B.x - A.x) - aside * (B.y - A.y)) / d,
            y = A.y + (along * (B.y - A.y) + aside * (B.x - A.x)) / d;
          if (best && best.x * best.x + best.y * best.y <= x * x + y * y) continue;
          if (placed.every(c => Math.hypot(c.x - x, c.y - y) > c.r + r - 1e-6)) best = { x, y };
        }
      placed.push({ ...best, r });
    }
    // the middle of the pack: a few steps away from its farthest circle
    let cx = 0,
      cy = 0,
      reach = 0;
    for (let i = 0; i < 200; i++) {
      let far = placed[0];
      reach = 0;
      for (const c of placed) {
        const d = Math.hypot(c.x - cx, c.y - cy) + c.r;
        if (d > reach) {
          reach = d;
          far = c;
        }
      }
      cx += ((far.x - cx) * 0.3) / (i + 1);
      cy += ((far.y - cy) * 0.3) / (i + 1);
    }
    return { placed, cx, cy, reach };
  }
  function nestedOf(node) {
    if (node < model.methodTreeEnd) return [];
    const own = patternOfNode(node);
    // a pattern of files shows the design patterns found inside it, a found one is whole
    if (own && own[0] == 1 && !isDescribed(node)) return [];
    let seats = nestedCache.get(node);
    if (seats) return seats;
    const all = patternsBelow(node),
      nodes = all.slice(0, nestedLimit);
    seats = [];
    if (nodes.length) {
      const pack = packCircles(nodes.map(v => Math.sqrt(weight[v] / weight[node]) * 1.04)),
        zoom = Math.min(1, 0.74 / pack.reach);
      seats = nodes.map((v, i) => ({
        node: v,
        x: (pack.placed[i].x - pack.cx) * zoom,
        y: (pack.placed[i].y - pack.cy) * zoom + 0.17,
        r: (pack.placed[i].r / 1.04) * zoom,
      }));
    }
    seats.count = all.length;
    nestedCache.set(node, seats);
    return seats;
  }
  // a group without a pattern of its own needs more room: its name is longer than the name of a pattern
  const isShell = (node, circle) =>
      circle.r >= (hasPattern(node) ? shellRadius : 96) &&
      circle.inner &&
      circle.inner.length > 0 &&
      circle.inner[0].seat.r * circle.r >= 12,
    nestedCircle = (circle, v) => {
      const r = v.r * circle.r;
      return {
        x: circle.x + v.x * circle.r,
        y: circle.y + v.y * circle.r,
        r,
        inner: r >= shellRadius ? nestedOf(v.node).map(seat => ({ ...seat, seat })) : [],
      };
    };
  // the parts of a new circle start where they stood, then slide to their seats
  function startNested(node, circle, old) {
    circle.inner = [];
    if (radiusOf(node) < shellRadius) return;
    circle.inner = nestedOf(node).map(seat => {
      const from = old.get(seat.node),
        start = from
          ? { x: (from.x - circle.x) / circle.r, y: (from.y - circle.y) / circle.r, r: from.r / circle.r }
          : { x: seat.x, y: seat.y, r: seat.r * 0.5 };
      return { node: seat.node, seat, ...start };
    });
  }
  // every circle on the screen by its node, the inner ones with their real place
  function withNested(map) {
    const all = new Map(map),
      add = (node, circle) => {
        if (!isShell(node, circle)) return;
        for (const v of circle.inner) {
          const c = { ...nestedCircle(circle, v), nested: true };
          if (!all.has(v.node)) all.set(v.node, c);
          add(v.node, c);
        }
      };
    for (const [node, circle] of map) add(node, circle);
    return all;
  }

  // drawing
  const fontFamily = '"Segoe UI","Noto Sans",Ubuntu,Arial,sans-serif',
    canvas = element("c"),
    ctx = canvas.getContext("2d"),
    reducedMotion = matchMedia("(prefers-reduced-motion:reduce)").matches,
    statusOrder = [3, 4, 0, 1, 2],
    statusCss = ["var(--az-p)", "var(--az-r)", "var(--az-l)", "var(--az-o)", "var(--az-f)"];
  let statusColors = [],
    lightColors = [],
    innerColors = [],
    stripeColor = "",
    standardColor = "",
    inkColor = "",
    mutedColor = "";
  function readColors() {
    if (!root.isConnected) return;
    const s = getComputedStyle(root),
      property = n => s.getPropertyValue(n).trim(),
      probe = c => {
        ctx.fillStyle = "#000";
        ctx.fillStyle = c;
        return ctx.fillStyle;
      },
      mix = (a, b, k) => {
        const x = t => [1, 3, 5].map(i => parseInt(probe(t).slice(i, i + 2), 16)),
          p = x(a),
          q = x(b);
        return "rgb(" + p.map((z, i) => Math.round(z * k + q[i] * (1 - k))) + ")";
      };
    statusColors = ["--az-p", "--az-r", "--az-l", "--az-o", "--az-f"].map(property);
    lightColors = statusColors.map(c => mix(c, property("--paper"), 0.13));
    innerColors = statusColors.map(c => mix(c, property("--paper"), 0.27));
    stripeColor = mix(statusColors[0], property("--paper"), 0.4);
    standardColor = property("--k-analyzer");
    inkColor = property("--ink");
    mutedColor = property("--muted");
  }
  function wrapText(t, mw, ml) {
    const o = [];
    let l = "";
    for (const v of t.split(" ")) {
      if (l && ctx.measureText(l + " " + v).width > mw) {
        o.push(l);
        l = v;
      } else l = l ? l + " " + v : v;
    }
    o.push(l);
    return o.length > ml || o.some(z => ctx.measureText(z).width > mw + 2) ? null : o;
  }
  function drawLabel(node, circle) {
    const radius = circle.r;
    if (radius < 30) return;
    const f = nodeInfo(node);
    for (let fs = Math.min(30, Math.max(12, radius / 4.6)) | 0; fs >= 11; fs--) {
      ctx.font = `650 ${fs}px ${fontFamily}`;
      const titleLines = wrapText(f.t, radius * 1.66, Math.max(2, Math.floor((radius * 1.25) / fs / 1.15)));
      if (!titleLines) continue;
      let D2 = [],
        fd = Math.min(17, Math.max(12, fs * 0.62));
      if (radius > 88 && f.d != f.t) {
        ctx.font = `${fd}px ${fontFamily}`;
        D2 = wrapText(f.d, radius * 1.5, Math.floor((radius * 0.72) / fd / 1.3)) || [];
      }
      const q = patternOfNode(node),
        mb = q && (q[0] == 2 || q[0] == 3),
        pn = q && q[1] && radius > 38 ? patternName(q[1]) + (mb ? "?" : "") : "";
      let pf = 0,
        PL = [];
      if (pn) {
        const fit1 = (radius * 1.6) / (pn.length * 0.6);
        PL = fit1 >= 11.5 ? [pn] : pn.split(" ");
        pf = Math.max(
          10.5,
          Math.min(13 + Math.max(0, (radius - 90) / 14), (radius * 1.6) / (Math.max(...PL.map(s => s.length)) * 0.6)),
        );
      }
      // rows from top to bottom: the name, the pattern, the description, the count
      const rows = [
        ...titleLines.map(t => [t, fs, 1.14, "650", inkColor]),
        ...PL.map(t => [t, pf, 1.25, "700", pn == "Custom" ? statusColors[3] : isDescribed(node) ? standardColor : statusColors[mb ? 1 : 0]]),
        ...D2.map(t => [t, fd, 1.32, "400", inkColor]),
      ];
      const inside = radius > 60 && !q ? nestedOf(node).count || 0 : 0;
      if (inside) rows.push([plural(inside, analyzerText.pattern) + analyzerText.inside, 12, 1.4, "700", statusColors[0]]);
      if (radius > 52) rows.push([formatNumber(weight[node]), 12.5, 1.5, "400", isPart(node) ? inkColor : mutedColor]);
      const T = rows.reduce((s, q) => s + q[1] * q[2], 0);
      if (T > radius * 1.72 && fs > 11) continue;
      let y = circle.y - T / 2;
      ctx.textAlign = "center";
      for (const [t, z, lh, wt, co] of rows) {
        ctx.fillStyle = co;
        ctx.font = `${wt} ${z}px ${fontFamily}`;
        ctx.fillText(t, circle.x, y + z * lh * 0.78);
        y += z * lh;
      }
      return;
    }
  }
  // an inner circle says its pattern first, its own name when there is room
  function drawInnerLabel(node, circle) {
    if (circle.r < 19) return;
    const name = patternTitle(node) + (isAlike(node) ? "?" : ""),
      title = isDescribed(node) ? patternName(patternOfNode(node)[1]) : nodeInfo(node).t;
    for (let size = Math.min(19, Math.max(11, circle.r / 3.6)); size >= 9.5; size -= 0.5) {
      ctx.font = `700 ${size}px ${fontFamily}`;
      const lines = wrapText(name, circle.r * 1.66, 2);
      if (!lines) continue;
      const small = Math.max(11, size * 0.8);
      ctx.font = `400 ${small}px ${fontFamily}`;
      const more = title && circle.r > 40 ? wrapText(title, circle.r * 1.6, 2) || [] : [];
      let y = circle.y - (lines.length * size * 1.15 + more.length * small * 1.2) / 2;
      ctx.textAlign = "center";
      for (const [text, z, weightOfFont, color] of [
        ...lines.map(t => [t, size, 700, inkColor]),
        ...more.map(t => [t, small, 400, inkColor]),
      ]) {
        ctx.fillStyle = color;
        ctx.font = `${weightOfFont} ${z}px ${fontFamily}`;
        ctx.fillText(text, circle.x, y + z * 0.9);
        y += z * (weightOfFont == 700 ? 1.15 : 1.2);
      }
      return;
    }
  }
  // the name of a shell stands in the free part above the inner circles
  function drawShellLabel(node, circle) {
    const q = patternOfNode(node),
      own = hasPattern(node),
      room = circle.r * 1.24;
    let title = own ? patternTitle(node) : nodeInfo(node).t,
      size = Math.min(24, Math.max(12, circle.r / 6.5));
    const width = () => {
      ctx.font = `700 ${size}px ${fontFamily}`;
      return ctx.measureText(title).width;
    };
    while (width() > room && size > 11) size -= 0.5;
    while (width() > room && title.length > 4) title = title.replace(/.…?$/, "…");
    const more = !own ? "" : isDescribed(node) ? patternName(q[1]) : nodeInfo(node).t,
      second = circle.r > 100 ? (more ? more + ", " : "") + formatNumber(weight[node]) : "";
    let y = circle.y - circle.r * 0.7 + (second ? 0 : size * 0.35);
    ctx.textAlign = "center";
    ctx.fillStyle = own ? statusColors[describedStatus(node) || 0] : inkColor;
    ctx.fillText(title, circle.x, y);
    if (!second) return;
    ctx.font = `400 12.5px ${fontFamily}`;
    if (ctx.measureText(second).width > circle.r * 1.5) return;
    ctx.fillStyle = mutedColor;
    ctx.fillText(second, circle.x, y + 16);
  }
  function fillCircle(circle, radius, color) {
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(circle.x, circle.y, radius, 0, 7);
    ctx.fill();
  }
  // a green circle that holds no whole pattern: only a part of a found one is here
  const isPart = node =>
    statusOrder.every(i => statusCounts[i][node] <= statusCounts[0][node]) &&
    statusCounts[0][node] > 0 &&
    !hasPattern(node) &&
    !nestedOf(node).count;
  // the stripes lie by the centre of the circle, so they do not run when it moves
  function drawStripes(circle, radius) {
    const width = Math.min(12, Math.max(2.5, radius * 0.14));
    ctx.save();
    ctx.beginPath();
    ctx.arc(circle.x, circle.y, radius, 0, 7);
    ctx.clip();
    ctx.translate(circle.x, circle.y);
    ctx.rotate(-Math.PI / 4);
    // under a name the stripes stay light, a circle without one is too small for a light colour
    ctx.fillStyle = radius < 30 ? statusColors[0] : stripeColor;
    for (let y = width / 2; y < radius; y += 2 * width) {
      ctx.fillRect(-radius, y, 2 * radius, width);
      ctx.fillRect(-radius, -y - width, 2 * radius, width);
    }
    ctx.restore();
  }
  function drawCircle(node, circle, inside) {
    // a pattern of files stays blue inside a design pattern too
    const files = describedStatus(node) == 4,
      share = i => (files && i > 2 ? (i == 4 ? statusCounts[3][node] + statusCounts[4][node] : 0) : statusCounts[i][node]),
      top = statusOrder.reduce((best, i) => (share(i) > share(best) ? i : best)),
      radius = Math.max(0.8, circle.r);
    // while the reader points at a find, every circle without its functions steps back
    const alpha = pointed.size && !flight && !pointed.has(node) ? 0.2 : 1;
    ctx.globalAlpha = alpha;
    if (radius < (inside ? 7 : 11)) fillCircle(circle, radius, statusColors[top]);
    else {
      const shell = isShell(node, circle);
      fillCircle(circle, radius, (inside ? innerColors : lightColors)[top]);
      if (top == 0 && isPart(node)) drawStripes(circle, radius);
      const lineWidth = inside ? Math.min(4, 1.2 + radius * 0.03) : Math.min(9, 2 + radius * 0.06);
      ctx.lineWidth = lineWidth;
      let angle = -Math.PI / 2;
      for (const s of statusOrder) {
        const turn = (share(s) / weight[node]) * 2 * Math.PI;
        if (!turn) continue;
        ctx.strokeStyle = statusColors[s];
        ctx.beginPath();
        ctx.arc(circle.x, circle.y, radius - lineWidth / 2, angle, angle + turn);
        ctx.stroke();
        angle += turn;
      }
      if (shell) {
        for (const v of circle.inner) if (!(flight && v.node == pinned)) drawCircle(v.node, nestedCircle(circle, v), true);
        ctx.globalAlpha = alpha;
        drawShellLabel(node, circle);
      } else if (inside) drawInnerLabel(node, circle);
      else drawLabel(node, circle);
    }
    if (node == selected || node == hovered) {
      ctx.strokeStyle = inkColor;
      ctx.lineWidth = node == selected ? 3 : 2;
      ctx.beginPath();
      ctx.arc(circle.x, circle.y, radius + (inside ? 1 : 2.5), 0, 7);
      ctx.stroke();
    }
    if (marked.has(node) || (alpha == 1 && pointed.has(node))) {
      // the same ink ring a hovered circle wears: the circles that hold the find's functions
      ctx.strokeStyle = inkColor;
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(circle.x, circle.y, radius + (inside ? 1 : 2.5), 0, 7);
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
  }
  function drawScene() {
    ctx.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
    ctx.clearRect(0, 0, width, height);
    for (const [node, seat] of circles) {
      if (flight && node == pinned) continue;
      const circle = placeCircle(node, seat);
      if (circle) drawCircle(node, circle);
    }
    // the chosen circle flies over all others, an inner one from its place in the shell
    const chosen = flight && withNested(circles).get(pinned);
    if (chosen) drawCircle(pinned, placeCircle(pinned, chosen));
  }
  function requestDraw() {
    if (!frameRequest) frameRequest = requestAnimationFrame(animationLoop);
  }
  function animationLoop(t) {
    frameRequest = 0;
    advanceFlight(t);
    if (heat > 0.02) {
      relaxCircles(1);
      heat *= circles.size > 1500 ? 0.95 : 0.972;
    }
    drawScene();
    if (heat > 0.02 || flight != flightTarget) requestDraw();
  }
  function fitToBox() {
    const b = element("box").getBoundingClientRect();
    if (!b.width) return;
    readColors();
    requestDraw();
    if (Math.abs(b.width - width) + Math.abs(b.height - height) < 1) return;
    // an open circle widens the box for its text: the picture keeps its size and waits for the way back
    if (curve.length && (selected >= 0 || (flight && b.width > width))) return;
    width = b.width;
    height = b.height;
    pixelRatio = Math.min(2, devicePixelRatio || 1);
    canvas.width = width * pixelRatio;
    canvas.height = height * pixelRatio;
    canvas.style.width = width + "px";
    canvas.style.height = height + "px";
    if (!curve.length) return;
    const ow = lastWidth,
      oh = lastHeight;
    fitAndRememberSize();
    if (circles.size && ow) {
      for (const d of circles.values()) {
        d.x *= width / ow;
        d.y *= height / oh;
      }
      for (let i = 0; i < 20; i++) relaxCircles(1);
    } else {
      circles = new Map();
      setPieces(pieceCount);
      for (let i = 0; i < (pieceCount > 1500 ? 14 : 60); i++) relaxCircles(1);
    }
    drawScene();
  }
  const resizeObserver = new ResizeObserver(() => {
    fitToBox();
    layTrees();
  });
  let lastWidth = 0,
    lastHeight = 0;
  function fitCanvas() {
    scale = Math.min(
      (Math.min(width, height) * 0.475) / Math.sqrt(actionCount),
      Math.sqrt((width * height * 0.46) / Math.PI / actionCount),
    );
    layoutNodes(width, height);
  }
  function fitAndRememberSize() {
    fitCanvas();
    lastWidth = width;
    lastHeight = height;
  }

  // flight of a chosen circle
  let flightTarget = 0,
    flight = 0,
    pinned = -1,
    lastFrameTime = 0;
  const smoothStep = t => (t <= 0 ? 0 : t >= 1 ? 1 : t * t * (3 - 2 * t)),
    backSeat = () => {
      const b = element("a").querySelector(".az-back");
      return b ? [b.offsetLeft + b.offsetWidth / 2, b.offsetTop + b.offsetHeight / 2, b.offsetWidth / 2 - 6] : [74, 74, 64];
    };
  let previousLevel = null;
  let shownFind = null; // the find whose page is open though it has no circle
  function deselect() {
    selected = -1;
    showPanel();
  }
  function closeDetails() {
    if (previousLevel != null) {
      element("z").value = previousLevel;
      previousLevel = null;
      updateLevel();
    }
    deselect();
  }
  function revealBox() {
    const m = element("box").getBoundingClientRect().top - root.querySelector("header").getBoundingClientRect().bottom;
    if (m < -2 && innerWidth <= 820) scrollBy({ top: m, behavior: reducedMotion ? "auto" : "smooth" });
  }
  function advanceFlight(t) {
    if (flight == flightTarget) {
      lastFrameTime = 0;
      return;
    }
    if (reducedMotion) flight = flightTarget;
    else {
      const d = lastFrameTime ? Math.min(50, t - lastFrameTime) : 16;
      lastFrameTime = t;
      flight = flightTarget ? Math.min(1, flight + d / 620) : Math.max(0, flight - d / 620);
    }
    if (flight == flightTarget) lastFrameTime = 0;
    if (!flight) fitToBox();
  }
  function placeCircle(n, d) {
    if (!flight) return d;
    if (n == pinned) {
      const e = smoothStep(flight / 0.85),
        [x, y, r] = backSeat();
      return { x: d.x + (x - d.x) * e, y: d.y + (y - d.y) * e, r: d.r + (r - d.r) * e, inner: e < 0.5 ? d.inner : null };
    }
    const e = smoothStep(flight * 1.45 - (0.45 * d.x) / width);
    return e >= 1 ? null : { x: d.x - e * (d.x + d.r + 24), y: d.y, r: d.r, inner: d.inner };
  }

  // slider
  function drawStage(percent) {
    const subtitle =
      percent == 0
        ? analyzerText.stageActions
        : pieceCount > model.methods.length
          ? analyzerText.stageGather
          : pieceCount == model.methods.length
            ? analyzerText.stageMethods
            : pieceCount > 300
              ? analyzerText.stageFiles
              : pieceCount > 60
                ? analyzerText.stageTasks
                : pieceCount > 14
                  ? analyzerText.stageAreas
                  : pieceCount > 1
                    ? analyzerText.stageGrow
                    : analyzerText.stageWhole;
    const c = curve[Math.round(percent)];
    // the same kinds the Found tab lists, counted once each among the active circles:
    // a kind with several named circles is still one pattern, not several
    let count = c[0];
    if (foundKinds.size) {
      const kinds = new Set();
      for (const n of activeNodes(pieceCount)) {
        const q = patternOfNode(n);
        if (q && (q[0] == 1 || q[0] == 4) && !q[5] && foundKinds.has(q[1])) kinds.add(q[1]);
      }
      count = kinds.size;
    }
    element("stage").innerHTML =
      `<b>${plural(pieceCount, analyzerText.piece)}${analyzerText.ofLogic}.</b> ${subtitle}.${count ? ` <b>${plural(count, analyzerText.pattern)}</b> ${analyzerText.cover} ${c[1]} % ${analyzerText.ofTheLogic}` : ""}`.replace(
        analyzerText.patternCover,
        analyzerText.patternCovers,
      );
  }
  function updateLevel() {
    const p = +element("z").value,
      q = piecesAt(p);
    element("pc").textContent = Math.round(p) + " %";
    element("z").style.setProperty("--v", p + "%");
    if (q != pieceCount || !circles.size) setPieces(q);
    if (pointedFinds.length) pointed = circlesOfFinds(pointedFinds);
    if (!curve.length) return;
    drawStage(p);
    showPanel();
  }
  function updateLevelAndDraw() {
    updateLevel();
    requestDraw();
  }
  element("z").oninput = () => {
    previousLevel = null;
    if (selected >= 0) deselect();
    updateLevel();
  };
  // Assemble: the command that reads the code again goes to the clipboard; a file cannot read the code itself
  // A file cannot run it either, but it can wait: it asks the file on the disk when it was written, and
  // loads itself again when that is another time than its own. A page from a server has no such time.
  const askEvery = 2000,
    askAtMost = 15 * 60 * 1000;
  // the map the command writes; a copy of it in another place never changes, so there is nothing to wait for
  const written = (/^cd (.+?) && /.exec(DT.run || "")?.[1] || "").replace(/'/g, "") + "/.lekalo14/map.html",
    isCopy = !decodeURIComponent(location.pathname).endsWith(written.replace(/^~/, ""));
  let waiting = 0,
    frame = null;
  function stopWaiting() {
    clearInterval(waiting);
    waiting = 0;
    frame?.remove();
    frame = null;
    element("assemble").classList.remove("waiting");
  }
  function waitForMap() {
    if (waiting || location.protocol != "file:" || isCopy) return;
    const end = Date.now() + askAtMost;
    element("assemble").classList.add("waiting");
    waiting = setInterval(() => {
      if (Date.now() > end || !root.isConnected) return stopWaiting();
      frame?.remove();
      frame = document.createElement("iframe");
      frame.hidden = true;
      frame.src = location.pathname + "?stamp";
      document.body.append(frame);
    }, askEvery);
  }
  addEventListener("message", e => {
    const stamp = frame && e.source == frame.contentWindow && e.data?.lekalo14Stamp;
    if (!stamp || stamp == document.lastModified) return;
    stopWaiting();
    try {
      sessionStorage.setItem("lekalo14-map-assembled", "1");
    } catch {}
    location.reload();
  });
  function showAssembled() {
    try {
      if (!sessionStorage.getItem("lekalo14-map-assembled")) return;
      sessionStorage.removeItem("lekalo14-map-assembled");
    } catch {
      return;
    }
    const button = element("assemble");
    button.classList.add("done");
    button.querySelector(".done-mark").addEventListener("animationend", () => button.classList.remove("done"), { once: true });
  }
  if (DT.run) {
    showAssembled();
    const how = element("run-how"),
      code = how.querySelector("code"),
      open = yes => {
        how.hidden = !yes;
        element("assemble").setAttribute("aria-expanded", yes);
      };
    element("run").hidden = false;
    code.textContent = DT.run;
    how.querySelector("span").textContent =
      location.protocol != "file:" ? analyzerText.assembleHow : isCopy ? analyzerText.assembleCopy.replace("{map}", written) : analyzerText.assembleWait;
    element("assemble").onclick = async () => {
      if (!how.hidden) return open(false);
      how.classList.remove("copied");
      open(true);
      waitForMap();
      let done = true;
      try {
        await navigator.clipboard.writeText(DT.run);
      } catch {
        // a page inside another one may have no right to the clipboard: the old way asks for none
        getSelection().selectAllChildren(code);
        done = document.execCommand("copy");
      }
      how.classList.toggle("copied", done);
      how.querySelector("b").textContent = done ? analyzerText.copied : analyzerText.copyIt;
    };
    document.addEventListener("click", e => !element("run").contains(e.target) && open(false));
    document.addEventListener("keydown", e => e.key == "Escape" && open(false));
  }

  // details
  function splitParts(n, m) {
    let s = [n];
    while (s.length < m) {
      const b = Math.max(...s);
      if (b < actionCount) break;
      if (s.length > 1 && b < model.methodTreeEnd && n >= model.methodTreeEnd) break;
      s = s.filter(v => v != b).concat(left[b], right[b]);
    }
    return s.sort((a, b) => weight[b] - weight[a]);
  }
  const hintLimit = 3; // finds told in one hint
  const statusBar = q =>
      `<div class="zbar">${statusOrder.map(i => (statusCounts[i][q] ? `<i data-hint="${i}" data-of="${q}"${i == 0 && isPart(q) ? ' class="part"' : ""} style="flex:${statusCounts[i][q]};--c:${statusCss[i]}"></i>` : "")).join("")}</div><div class="zkey">${legendHtml(q)}</div>`,
    legendHtml = q =>
      [
        [3, analyzerText.described],
        [4, analyzerText.describedFiles],
        [0, analyzerText.inPattern],
        [1, analyzerText.repeatedNoPattern],
        [2, analyzerText.outsidePatterns],
      ]
        .filter(([i]) => i < 3 || DT.lk)
        .map(([i, t]) => `<span data-hint="${i}" data-of="${q}" style="--c:${statusCss[i]}">${t} ${Math.round((100 * statusCounts[i][q]) / weight[q])} %</span>`)
        .join("") +
      // the whole project and a circle in stripes tell what the stripes mean
      (statusCounts[0][q] && (q == nodeCount - 1 || isPart(q)) ? `<span class="part" style="--c:${statusCss[0]}">${analyzerText.partInStripes}</span>` : "");
  const copyWord = (DT.lk && DT.lk.w) || "copy";
  const fileLink = (p, name = p) => (options.file ? options.file(p, name) : `<span class="mid">${escapeHtml(name)}</span>`);
  /* The files of a group as a tree. The folders of the providers have the same shape, so they stand as one folder {provider};
     a file many providers have is one row that opens into the list of them. */
  // {path: copy} of a group: the files of its methods, and for a described design pattern every file of the copies met here
  function filesUnder(n, methods) {
    const found = new Map([...methods.keys()].map(i => [model.methods[i][2], model.methods[i][3]])),
      q = patternOfNode(n);
    if (q && q[6]) {
      const design = DT.lk.g.findIndex(one => one[0] == q[5]);
      for (const [copy, files] of DT.lk.fd[design] || [])
        if (files.some(i => found.has(DT.lk.fs[i]))) for (const i of files) if (!found.has(DT.lk.fs[i])) found.set(DT.lk.fs[i], copy);
    } else if (q && !q[5] && q[2]) {
      // the file that makes the choice stands in the list, though its methods are not parts of the pattern
      const sign = (DT.fg || []).find(g => g[0] == q[1] && q[2].includes(`${g[2]}:${g[3]}`));
      if (sign && choiceOf(sign)?.role && !found.has(sign[2]))
        found.set(sign[2], model.methods.find(m => m[2] == sign[2])?.[3]);
    }
    return found;
  }
  // the role as the catalogue of the pattern names it: Context, Strategy, ConcreteStrategy
  const roleName = text => (text ? ` <span class="is">- <em>${escapeHtml(text)}</em></span>` : "");
  // roles: { path: role }, read from the code; a file the catalogue has no name for stands without one
  // proposed: { path: row } of files that are not there yet, so the tree of today and the proposed one look the same
  function fileTree(found, roles = new Map(), proposed = new Map()) {
    const roleMark = paths => {
      const names = [...new Set(paths.map(path => roles.get(path)))];
      return names.length == 1 ? roleName(names[0]) : "";
    };
    const newFolder = () => ({ folders: new Map(), files: new Map(), all: new Set() }),
      top = newFolder(),
      one = `{${copyWord}}`;
    for (const [path, provider] of found) {
      const parts = path.split("/"),
        at = provider ? parts.indexOf(provider) : -1,
        name = parts.pop();
      if (at >= 0 && at < parts.length) parts[at] = one;
      const row = proposed.get(path),
        real = row?.role == "next" ? [] : row?.files || [path];
      let folder = top;
      for (const part of parts) {
        if (!folder.folders.has(part)) folder.folders.set(part, newFolder());
        folder = folder.folders.get(part);
        for (const one of real) folder.all.add(one);
      }
      if (!folder.files.has(name)) folder.files.set(name, new Map());
      folder.files.get(name).set(path, provider);
    }
    const byName = (a, b) => a[0].localeCompare(b[0]),
      count = n => `<span class="mid">${plural(n, analyzerText.file)}</span>`,
      nextLast = (a, b) => isNext(a) - isNext(b) || byName(a, b),
      isNext = ([, places]) => +(proposed.get([...places.keys()][0])?.role == "next"),
      fileRow = ([name, places]) => {
        const row = proposed.get([...places.keys()][0]);
        if (row?.files)
          return `<li><details><summary><span>${escapeHtml(name)}</span>${roleMark([row.path])} ${count(row.files.length)}</summary><p>${row.files.map(path => fileLink(path, copyOf(path, row.path))).join(", ")}</p></details></li>`;
        if (row?.state) {
          const tail = row.role == "next" ? (row.subject ? analyzerText.nextSubject : analyzerText.nextOne) : row.state == "moved" ? fileLink(row.from, analyzerText.moved) : analyzerText.isNew;
          return `<li><span class="${row.state}">${escapeHtml(name)}</span>${roleMark([row.path])} <span class="mid">${tail}</span></li>`;
        }
        if (places.size == 1) return `<li>${fileLink([...places.keys()][0], name)}${roleMark([...places.keys()])}</li>`;
        const list = [...places].map(([path, provider]) => [provider || path, path]).sort(byName);
        return `<li><details><summary><span>${escapeHtml(name)}</span>${roleMark([...places.keys()])} ${count(places.size)}</summary><p>${list.map(([label, path]) => fileLink(path, label)).join(", ")}</p></details></li>`;
      };
    // the first folder with a choice is open, the deeper ones while the tree fits on a screen
    const only = folder => (folder.folders.size == 1 && !folder.files.size ? only([...folder.folders.values()][0]) : folder),
      shown = new Set(),
      queue = [only(top)];
    let rows = 0;
    for (const folder of queue) {
      const more = folder.folders.size + folder.files.size;
      if (shown.size && rows + more > 34) continue;
      rows += more;
      shown.add(folder);
      queue.push(...[...folder.folders].sort(byName).map(x => only(x[1])));
    }
    function folderRow([name, folder]) {
      // a folder with nothing but one folder inside stands on one line with it
      while (folder.folders.size == 1 && !folder.files.size) {
        const [[inner, next]] = folder.folders;
        name += "/" + inner;
        folder = next;
      }
      return `<li><details${shown.has(folder) ? " open" : ""}><summary><b>${escapeHtml(name).replace(one, `<i>${one}</i>`)}/</b> ${count(folder.all.size)}</summary>${rowsOf(folder)}</details></li>`;
    }
    const rowsOf = folder =>
      `<ul>${[...folder.folders].sort(byName).map(folderRow).join("")}${[...folder.files].sort(nextLast).map(fileRow).join("")}</ul>`;
    return `<div class="az-files">${rowsOf(top)}</div>`;
  }
  const icon = options.icon || "";
  // The score is a fact of the project: it is counted once, on the criteria the page opens with.
  function drawScore() {
    const box = element("score"),
      whole = nodeCount - 1,
      say = { number: formatNumber, count: plural };
    if (!DT.sc || !box.hidden || nodeCount < 2) return;
    const share = i => statusCounts[i][whole],
      kept = share(0) + share(3) + share(4),
      groups = [];
    for (let n = whole, stack = [whole]; stack.length;) {
      n = stack.pop();
      if (n < model.methodTreeEnd) continue;
      const q = patternOfNode(n);
      if (q && !q[5] && q[0] == 3) groups.push([nodeInfo(n).t, "", weight[n]]);
      else stack.push(left[n], right[n]);
    }
    const rules = [
      {
        id: "repeat",
        share: kept + share(1) ? kept / (kept + share(1)) : 1,
        bad: groups.length,
        all: kept + share(1),
        worst: groups.sort((a, b) => b[2] - a[2]).slice(0, 5),
      },
      ...DT.sc,
    ].map(d => {
      const text = analyzerText.scoreRules[d.id],
        most = analyzerText.scorePoints,
        points = d.share >= 1 && !d.bad ? most : d.share >= 0.9 ? 2 : d.share > 0.5 ? 1 : 0;
      return { ...d, text, points, most, lost: most - points, percent: Math.round(100 * (1 - d.share)) || "less than 1" };
    });
    const total = rules.reduce((sum, d) => sum + d.points, 0),
      losing = rules.filter(d => d.lost > 0).sort((a, b) => b.lost - a.lost || a.share - b.share),
      textOf = (d, key) => (typeof d.text[key] == "function" ? d.text[key](d) : d.text[key]),
      gain = d => `+${d.lost}`,
      place = (d, [path, name, n]) =>
        `<li>${d.id == "repeat" ? escapeHtml(path) : path.includes("{") ? `<code>${escapeHtml(path)}</code>` : fileLink(path)}${d.id == "copied" ? (name == path ? analyzerText.scoreSameFile : `${analyzerText.scoreLike}${fileLink(name)}`) : name ? ` <b>${escapeHtml(name)}</b>` : ""} <span class="mid">${d.text.unit(n, say)}</span></li>`;
    box.innerHTML = `<button aria-expanded="false" aria-controls="score-why"><b>${analyzerText.score}</b><span class="bricks" style="--h:${25 + 4 * total}" aria-hidden="true">${Array.from({ length: 30 }, (_, i) => `<i${i < total ? ' class="on"' : ""}></i>`).join("")}</span><b>${total}${analyzerText.scoreOf}</b><span class="mid">${
      losing.length
        ? losing
            .slice(0, 2)
            .map(d => `${gain(d)} ${textOf(d, "short")}`)
            .join(", ")
        : analyzerText.scoreBest
    }</span></button>
<div id="score-why" role="region" aria-label="${analyzerText.scoreTitle}"><p class="mid">${analyzerText.scoreNote}</p>${[
      ...losing,
      ...rules.filter(d => d.lost <= 0),
    ]
      .map(
        d =>
          `<section><h3>${d.text.name}<span style="--h:${25 + 40 * d.points}">${d.points} of ${d.most}</span></h3>${
            d.lost > 0
              ? `<p>${d.text.fact(d, say)}.</p><p><b class="todo">${analyzerText.scoreDo}</b>${textOf(d, "todo")} <b class="gain">${gain(d)}</b></p><ul>${d.worst.map(row => place(d, row)).join("")}</ul>`
              : `<p class="mid">${d.all === 0 ? analyzerText.scoreNothing : analyzerText.scoreKept}</p>`
          }</section>`,
      )
      .join("")}</div>`;
    box.hidden = false;
    fitToBox();
  }
  // it opens with the mouse on the bricks; a click keeps it open until the next click beside it
  element("score").addEventListener("click", e => {
    if (e.target.closest("#score > button")) pinScore(!element("score").classList.contains("open"));
  });
  function pinScore(open) {
    element("score").classList.toggle("open", open);
    element("score").querySelector("button")?.setAttribute("aria-expanded", open);
  }
  document.addEventListener("click", e => !e.target.closest("#score") && pinScore(false), true);
  document.addEventListener("keydown", e => e.key == "Escape" && pinScore(false));
  function showPanel() {
    const node = selected;
    shownFind = null;
    element("legend").innerHTML = legendHtml(nodeCount - 1);
    drawScore();
    flightTarget = node < 0 ? 0 : 1;
    element("a").classList.toggle("open", node >= 0);
    requestDraw();
    if (node < 0) return;
    pinned = node;
    const nodeDetails = nodeInfo(node),
      hs = actionsIn(node),
      ms = new Map();
    for (const i of hs) ms.set(model.actions[i][0], (ms.get(model.actions[i][0]) || 0) + 1);
    const files = filesUnder(node, ms),
      pr = new Set();
    for (const i of ms.keys()) {
      if (model.methods[i][3]) pr.add(model.methods[i][3]);
    }
    const col = (...t) => `<section>${t.join("")}</section>`,
      head = `<h2>${escapeHtml(nodeDetails.t)}</h2>${nodeDetails.d == nodeDetails.t ? "" : `<p>${escapeHtml(nodeDetails.d)}${/[.!?]$/.test(nodeDetails.d) ? "" : "."}</p>`}<p class="mid">${plural(weight[node], analyzerText.action)}, ${plural(ms.size, analyzerText.method)}, ${plural(files.size, analyzerText.file)}${pr.size ? ", " + plural(pr.size, copyWord) : ""}</p>`;
    let body = "";
    if (node < model.methodTreeEnd) {
      const m = model.methods[model.actions[hs[0]][0]];
      const box = patternBox(node);
      if (box) body = col(box, statusBar(node));
      body += col(
        `<p><code>${escapeHtml(m[0])}::${escapeHtml(m[1])}</code><br>${fileLink(m[2])}</p><h3>${analyzerText.actionsInOrder}</h3><ul>${hs
          .sort((a, b) => model.actions[a][2] - model.actions[b][2])
          .map(
            i =>
              `<li>${escapeHtml(model.criteria[model.actions[i][1]][0])} <span class="mid">${analyzerText.line} ${model.actions[i][2]}</span><br><code>${escapeHtml(model.actions[i][3])}</code></li>`,
          )
          .join("")}</ul>`,
      );
      if (box) body += col(filesBox(node, files));
    } else {
      body =
        col(patternBox(node), statusBar(node), `<h3>${analyzerText.actionsInside}</h3>${criteriaChart(node)}`, yamlBox(node)) +
        col(
          `<h3>${analyzerText.madeOf}</h3><ul>${partsOf(node)
            .map(q => {
              const z = nodeInfo(q);
              return `<li><button data-n="${q}"><b>${escapeHtml(z.t)}</b> <span class="mid">${formatNumber(weight[q])}</span>${z.d === z.t ? "" : `<br><span class="mid">${escapeHtml(z.d)}</span>`}</button></li>`;
            })
            .join("")}</ul>`,
        ) +
        col(filesBox(node, files));
    }
    const y = element("a").querySelector(".az-body"),
      same = element("a").dataset.n == node,
      top = y && same ? y.scrollTop : 0;
    element("a").dataset.n = node;
    element("a").innerHTML =
      `<div class="az-top"><button class="az-back" data-close title="${analyzerText.back}" aria-label="${analyzerText.back}"></button><div>${head}</div></div><div class="az-body">${body}</div>`;
    layTrees();
    if (top) element("a").querySelector(".az-body").scrollTop = top;
  }
  // a described design pattern is made of its own parts, any other group of the parts that joined last
  const partsOf = n => {
    const q = patternOfNode(n);
    const inside = q && q[5] ? patternsBelow(n) : [];
    return inside.length > 1 ? inside : splitParts(n, 12);
  };
  // a design pattern of our own: the icon of a design pattern and no Google, no book knows it
  const customMark = `<strong>${options.icons?.design || ""}<span class="known">Custom</span></strong>`;
  // the name asks Google about the pattern, as on the page of a design pattern of .lekalo14
  const googleLink = name =>
    `<a class="known" href="https://www.google.com/search?q=${encodeURIComponent("design pattern " + name.toLowerCase())}" target="_blank" rel="noopener noreferrer" title="${analyzerText.askGoogle}">${name} ${analyzerText.patternWord} ↗</a>`;
  // the largest circle that bears the name of a described pattern, or -1
  function describedCircle(name) {
    let target = -1;
    for (let n = 0; n < nodeCount; n++) if (patternOfNode(n)?.[5] == name && (target < 0 || weight[n] > weight[target])) target = n;
    return target;
  }
  // A circle without a name whose logic lies in the files of one described pattern is a part of it: the nearest design
  // pattern, or the pattern of files when no design pattern holds it. A circle that holds the whole pattern is no part.
  let ownerOfFile = null;
  function partOfDescribed(n) {
    const pattern = patternOfNode(n);
    if (!DT.lk || isDescribed(n) || (pattern && pattern[0] != 2 && pattern[0] != 3) || partOfFind(n)) return null;
    ownerOfFile ||= new Map(DT.cls.map((one, i) => [DT.files[one[1]], DT.lk.c[i]]).filter(([, group]) => group >= 0));
    const counts = new Map();
    for (const a of actionsIn(n))
      for (let group = ownerOfFile.get(model.methods[model.actions[a][0]][2]) ?? -1; group >= 0; group = DT.lk.g[group][2])
        counts.set(group, (counts.get(group) || 0) + 1);
    const inside = new Set(patternsBelow(n).map(v => patternOfNode(v)?.[5])),
      groups = [...counts].filter(([group, count]) => count >= DT.pj.share * weight[n] && !inside.has(DT.lk.g[group][0])),
      design = groups.filter(([group]) => DT.lk.g[group][4] > 0),
      best = (design.length ? design : groups).reduce((a, b) => (a && a[1] <= b[1] ? a : b), null);
    return best && { group: DT.lk.g[best[0]], number: best[0], share: Math.round((100 * best[1]) / weight[n]) };
  }
  function describedPartBox({ group: [name, , , kind, copies], share }) {
    const circle = describedCircle(name),
      known = !kind ? "" : kind == "Custom" ? customMark : `<strong>${options.icons?.standard || icon}${googleLink(kind)}</strong>`;
    return `<div class="pt"><p class="own${copies ? "" : " files"}">${copies ? analyzerText.partOfDesign : analyzerText.partOfPattern} ${options.pattern ? options.pattern(name, !!copies) : `<b>${escapeHtml(name)}</b>`}</p>${known}${share < 100 ? `<p>${analyzerText.belongs(share)}</p>` : ""}${circle >= 0 ? `<button data-n="${circle}">${analyzerText.showWholePattern}</button>` : ""}</div>`;
  }
  function partBox(part) {
    const entry = part.entry,
      index = foundFlat.indexOf(entry),
      button =
        namedCircle(entry) >= 0 && index >= 0
          ? `<button data-find-open="${index}">${analyzerText.showWholePattern}</button>`
          : "";
    return `<div class="pt"><p class="new">${analyzerText.notDescribed}</p><strong>${icon}${analyzerText.partOf}${googleLink(patternName(entry.kind))}</strong><p class="mid">${escapeHtml(model.patternDescriptions[entry.kind] || "")}</p><p>${part.piece ? analyzerText.pieceHere(escapeHtml(entry.name)) : analyzerText.partHere(escapeHtml(entry.name), part.parts, entry.sign[4])}</p>${button}</div>`;
  }
  // the patterns a circle holds when it is none itself; those of its part are told by the part
  const patternsInside = n => (n < model.methodTreeEnd || patternOfNode(n) || partOfFind(n) ? [] : patternsBelow(n).filter(v => !isAlike(v)));
  const insideList = nodes =>
    `<ul>${nodes
      .slice(0, insideLimit)
      .map(
        v =>
          `<li><button data-n="${v}"><b>${isDescribed(v) ? options.iconOf(patternOfNode(v)[5]) : icon}${patternTitle(v)}</b> ${escapeHtml(isDescribed(v) ? patternName(patternOfNode(v)[1]) : nodeInfo(v).t)} <span class="mid">${formatNumber(weight[v])}</span></button></li>`,
      )
      .join("")}</ul>`;
  // the pattern stands in a part of the circle: its own box, how much of the circle it is, and the way to it
  function insideBox(n, inside) {
    const share = Math.round((100 * inside.reduce((sum, v) => sum + weight[v], 0)) / weight[n]);
    if (inside.length > 1)
      return `<div class="pt"><h3>${analyzerText.patternsInside}</h3><p>${analyzerText.manyInside(share)}</p>${insideList(inside)}</div>`;
    return patternBox(inside[0]).replace(
      /<\/div>$/,
      () => `<p>${analyzerText.oneInside(share)}</p><button data-n="${inside[0]}">${analyzerText.showWholePattern}</button></div>`,
    );
  }
  function patternBox(n) {
    const pattern = patternOfNode(n);
    const part = !pattern || !pattern[1] ? partOfFind(n) : null;
    if (part) return partBox(part);
    if (n < model.methodTreeEnd && !wholeFinds.has(n)) return "";
    const owner = partOfDescribed(n);
    if (owner) return describedPartBox(owner);
    if (!pattern) {
      const inside = patternsInside(n);
      if (inside.length) return insideBox(n, inside);
      let u = parentOf[n];
      while (u >= 0 && !hasPattern(u)) u = parentOf[u];
      const joined = u >= 0 && !isDescribed(u) && patternOfNode(u);
      // a green circle never says that it has no pattern: it is a piece of the one it joins
      if (joined && joined[1] && [1, 4].includes(joined[0]) && isGreen(n))
        return `<div class="pt"><p class="new">${analyzerText.notDescribed}</p><strong>${icon}${analyzerText.partOf}${googleLink(patternName(joined[1]))}</strong><p class="mid">${escapeHtml(model.patternDescriptions[joined[1]] || "")}</p><p>${analyzerText.furtherOnSlider.trim()} ${patternTitle(u)}.</p><button data-n="${u}">${analyzerText.showWholePattern}</button></div>`;
      return `<div class="pt no"><strong>${analyzerText.noPatternYet}</strong><p>${analyzerText.noSharedContract}${u >= 0 && (isDescribed(u) || patternOfNode(u)[0] == 1) ? `${analyzerText.furtherOnSlider}${patternTitle(u)}.` : ""}</p></div>`;
    }
    const s = pattern[0],
      nm = patternName(pattern[1]);
    return `<div class="pt${s == 2 || s == 3 ? " no" : ""}">${describedBox(pattern)}${pattern[5] || (s != 1 && s != 3) || mostlyDescribed(n) ? "" : `<p class="new">${analyzerText.notDescribed}</p>`}${nm == "Custom" ? customMark : nm ? `<strong>${pattern[5] ? options.icons?.standard || icon : icon}${s == 1 || s == 4 ? "" : analyzerText.canBecome}${s == 3 ? nm : googleLink(nm)}</strong><p class="mid">${escapeHtml(model.patternDescriptions[pattern[1]] || "")}</p>` : ""}${pattern[2] ? `<p>${escapeHtml(pattern[2][0].toUpperCase() + pattern[2].slice(1))}.</p>` : ""}${pattern[3] ? `<p>${s == 1 ? analyzerText.differs : analyzerText.missing}${escapeHtml(pattern[3])}.</p>` : ""}${
      s == 4 && !pattern[5]
        ? `<h3>${analyzerText.patternsInside}</h3>${insideList(pattern[4])}`
        : ""
    }</div>`;
  }
  // the files of today, or the files the found pattern would have; the choice stays for the next circles
  let showProposed = false;
  let typesWithPaths = null,
    typeAt = null;
  // most of the circle is described already: the page of that pattern shows its files
  const mostlyDescribed = n => statusCounts[3][n] + statusCounts[4][n] >= weight[n] / 2;
  function readTypes() {
    if (typesWithPaths) return;
    typesWithPaths = DT.tp.map(([name, at, kind, parents]) => [name, typeof at == "number" ? DT.files[at] : at, kind, parents]);
    typeAt = new Map(typesWithPaths.map(([name, path], i) => [name + "\n" + path, i]));
  }
  const choiceOf = sign =>
    sign && {
      // the chooser's role is the one in the pattern's own dictionary that is none of the parts
      role: Object.keys(DT.pw?.[sign[0]] || {}).find(k => !["contract", "shared", "variant", "other"].includes(k)),
      others: ["decorator", "proxy", "chain_of_responsibility"].includes(sign[0]),
      hides: sign[0] == "module",
      leads: sign[0] == "template_method",
      name: sign[1],
      place: sign[2],
      parts: sign[6],
    };
  // The files the code tells no role of. The files of one part of a described pattern are of one kind, so the only role
  // seen among them is the role of all; and a pattern with one participant gives its name to every file.
  const fillRoles = (roles, paths, words, parts) => {
    const names = [...new Set(Object.values(words || {}))];
    for (const part of parts) {
      const seen = [...new Set(part.map(path => roles.get(path)).filter(Boolean))];
      if (seen.length == 1) for (const path of part) if (!roles.has(path)) roles.set(path, seen[0]);
    }
    if (names.length == 1) for (const path of paths) if (!roles.has(path)) roles.set(path, names[0]);
    return roles;
  };
  // { path: role } a person wrote in .lekalo14 beside the parts of a design pattern
  function writtenRoles(q) {
    const design = q && q[6] ? DT.lk.g.findIndex(one => one[0] == q[5]) : -1;
    return new Map(((design >= 0 && DT.lk.fw?.[design]) || []).flatMap(([role, files]) => files.map(i => [DT.lk.fs[i], role])));
  }
  // { path: role } of the files as they are: of a design pattern .lekalo14 describes, or of one the analyzer found
  function rolesToday(n, found) {
    const part = partOfFind(n);
    if (part) {
      const named = namedCircle(part.entry);
      if (named >= 0) return rolesToday(named, found);
      // no named circle: the roles come from the find's own parts, sign[6]: name, file
      const roles = new Map();
      for (const f of foundFiles(part.entry.sign)) if (f.role) roles.set(f.path, f.role);
      return roles;
    }
    const owner = n < model.methodTreeEnd ? null : partOfDescribed(n);
    if (owner) {
      const [name, , , , copies] = owner.group,
        circle = copies ? describedCircle(name) : -1;
      return circle >= 0
        ? rolesToday(circle, new Map((DT.lk.fd[owner.number] || []).flatMap(([copy, files]) => files.map(i => [DT.lk.fs[i], copy]))))
        : writtenRoles({ 5: name, 6: copies });
    }
    const q = patternOfNode(n),
      inside = q ? [] : patternsInside(n).slice(0, insideLimit);
    if (inside.length) return new Map(inside.flatMap(v => [...rolesToday(v, found)]));
    let rows = null,
      words = null;
    if (DT.tp && q && q[6]) {
      const kind = kindWord(DT.lk.g.find(one => one[0] == q[5])[3]);
      words = DT.pw[kind];
      if (!words) return writtenRoles(q);
      readTypes();
      const members = typesWithPaths.map((_, t) => t).filter(t => found.has(typesWithPaths[t][1]) && typesWithPaths[t][2] != "module"),
        sign = (DT.fg || []).find(g => g[0] == kind && found.has(g[2]));
      if (members.length || sign) rows = architectureOf({ types: typesWithPaths, members, choice: choiceOf(sign), all: DT.files, copyWord });
    } else if (q && !q[5]) {
      words = DT.pw[q[1]];
      rows = proposedFiles(n);
    }
    const roles = new Map();
    if (words)
      for (const row of rows || [])
        if (row.state != "new") for (const path of row.files || [row.from || row.path]) if (!roles.has(path)) roles.set(path, words[row.role]);
    if (q && !q[5] && words && q[2]) {
      // the choice file keeps its role even when no proposed files are drawn for it
      const sign = (DT.fg || []).find(g => g[0] == q[1] && q[2].includes(`${g[2]}:${g[3]}`)),
        choice = choiceOf(sign);
      if (choice?.role && words[choice.role] && !roles.has(choice.place)) roles.set(choice.place, words[choice.role]);
    }
    const described = q && q[6] ? DT.lk.g.findIndex(one => one[0] == q[5]) : -1,
      parts = (described >= 0 && DT.lk.fr?.[described]) || [];
    return new Map([...fillRoles(roles, found.keys(), words, parts.map(part => part.map(i => DT.lk.fs[i]))), ...writtenRoles(q)]);
  }
  function proposedFiles(n) {
    const part = partOfFind(n);
    if (part) {
      const named = namedCircle(part.entry);
      return named >= 0 ? proposedFiles(named) : null;
    }
    const pattern = patternOfNode(n);
    if (!DT.tp || !pattern || pattern[5] || (pattern[0] != 1 && pattern[0] != 3)) return null;
    const sign = (DT.fg || []).find(g => g[0] == pattern[1] && pattern[2].includes(`${g[2]}:${g[3]}`)),
      // a pattern of one file says nothing about the parts that are crowded in it
      crowdedInOne = sign && new Set(sign[6].map(p => (typeof p == "number" ? DT.tp[p][1] : p[1]))).size == 1;
    if (mostlyDescribed(n) && !crowdedInOne) return null;
    const words = DT.pw[pattern[1]] || {};
    readTypes();
    const members = [...new Set(actionsIn(n).map(i => model.methods[model.actions[i][0]]).map(m => typeAt.get(m[0] + "\n" + m[2])))].filter(
        t => t !== undefined && DT.tp[t][2] != "module",
      );
    if (!sign && members.length < 2) return null;
    const rows = architectureOf({
      types: typesWithPaths,
      members,
      choice: choiceOf(sign),
      all: DT.files,
      copyWord: DT.prov.length ? copyWord : "folder",
      repeats: pattern[0] == 3 || pattern[2].includes("share a name"),
    });
    for (const row of rows || []) row.word = words[row.role == "next" ? "variant" : row.role];
    return rows;
  }
  // the Found list: one group per pattern kind, the finds of the signs first, then the largest
  // named circle of the kind that no sign stands behind. A proof of a sign does not depend on
  // the shape of the circles, so the signs are listed whether a circle names them or not.
  // Pure: finds and circles come in already read, groups come out ordered by number of finds.
  const buildFoundList = (finds, circles) => {
    const groups = new Map();
    const push = (kind, entry) => {
      const group = groups.get(kind) || groups.set(kind, { kind, entries: [] }).get(kind);
      group.entries.push(entry);
    };
    for (const f of finds) push(f.kind, f);
    const best = new Map();
    for (const c of circles) {
      if (finds.some(f => f.kind == c.kind && f.place && c.description.includes(f.place))) continue;
      const cur = best.get(c.kind);
      if (!cur || c.weight > cur.weight || (c.weight == cur.weight && c.node < cur.node)) best.set(c.kind, c);
    }
    for (const c of best.values()) push(c.kind, c);
    return [...groups.values()].sort(
      (a, b) => b.entries.length - a.entries.length || patternName(a.kind).localeCompare(patternName(b.kind)),
    );
  };
  // the files of a sign, choice file first with its line, then the other files with their roles
  function foundFiles(sign) {
    const kind = sign[0],
      choice = choiceOf(sign),
      words = DT.pw?.[kind] || {},
      seen = new Set(),
      out = [];
    const add = (path, line) => {
      if (path && !seen.has(path)) {
        seen.add(path);
        out.push({ path, line: line || 0, role: "" });
      }
    };
    // the file that chooses, or the one that keeps the order of the steps
    if (choice?.role || choice?.leads) add(sign[2], sign[3]);
    const numeric = [];
    if (DT.tp) {
      readTypes();
      for (const p of sign[6] || []) {
        if (typeof p == "number") {
          numeric.push(p);
          if (typesWithPaths[p]) add(typesWithPaths[p][1]);
        } else if (p[1]) add(p[1]);
        else add(sign[2]);
      }
    } else {
      for (const p of sign[6] || []) if (typeof p != "number") add(p[1] || sign[2]);
    }
    for (const [m] of sign[5] || []) {
      const classIndex = DT.m[m]?.[0];
      if (classIndex !== undefined && DT.cls[classIndex]) add(DT.files[DT.cls[classIndex][1]]);
    }
    let roleMap = new Map();
    if (DT.tp && (numeric.length || choice)) {
      try {
        const rows = architectureOf({ types: typesWithPaths, members: numeric, choice, all: DT.files, copyWord });
        if (rows)
          for (const row of rows)
            if (row.state != "new")
              for (const path of row.files || [row.from || row.path])
                if (!roleMap.has(path) && words[row.role]) roleMap.set(path, words[row.role]);
      } catch {}
    }
    for (const f of out)
      f.role = roleMap.get(f.path) || (f.path == sign[2] && choice?.role ? words[choice.role] : "") || words.variant || "";
    return out;
  }
  // the kind of a described design pattern as the signs spell it: Pipes and Filters is pipes_and_filters
  const kindWord = kind => kind.toLowerCase().replace(/\W+/g, "_");
  // .lekalo14 already describes this sign: a design pattern of the same kind holds all its files in one copy
  function isDescribedFind(sign, files) {
    return (DT.lk?.g || []).some(([, , , kind], design) => {
      if (kindWord(kind) !== sign[0]) return false;
      return (DT.lk.fd?.[design] || []).some(([, list]) => {
        const theirs = new Set(list.map(i => DT.lk.fs[i]));
        return files.every(f => theirs.has(f.path));
      });
    });
  }
  // the files of a named circle, with the roles the Files list gives them
  function criteriaFiles(node, q) {
    const found = new Map(),
      seen = new Set(),
      out = [];
    for (const a of actionsIn(node)) {
      const m = model.methods[model.actions[a][0]];
      found.set(m[2], m[3]);
      if (!seen.has(m[2])) {
        seen.add(m[2]);
        out.push({ path: m[2], line: 0, role: "" });
      }
    }
    const roles = rolesToday(node, found),
      words = DT.pw?.[q[1]] || {};
    for (const f of out) f.role = roles.get(f.path) || words.variant || "";
    return out;
  }
  // all finds: the signs .lekalo14 does not describe, plus the largest named circle per kind
  // the place of every method of the data among the methods of the model
  function methodPlaces() {
    const byKey = new Map();
    model.methods.forEach((m, pos) => {
      const key = m[0] + "\n" + m[1] + "\n" + m[2];
      if (!byKey.has(key)) byKey.set(key, pos);
    });
    return byKey;
  }
  // A find whose parts all stand in one method: the circle of that method is the whole pattern,
  // and no group is needed to give it the name. { circle: its pattern }
  function findsInOneMethod() {
    const wholes = new Map(),
      byKey = methodPlaces();
    for (const [kind, name, file, line, partCount, owners] of DT.fg || []) {
      if (owners.length != 1 || owners[0][1].length < partCount) continue;
      const method = DT.m[owners[0][0]],
        words = (DT.pj.signs || []).find(s => s.kind == kind),
        pos = method && byKey.get(DT.cls[method[0]][0] + "\n" + method[1] + "\n" + DT.files[DT.cls[method[0]][1]]);
      if (pos === undefined || !words) continue;
      let node = model.actions.findIndex(a => a[0] == pos);
      if (node < 0) continue;
      while (parentOf[node] >= 0 && parentOf[node] < model.methodTreeEnd) node = parentOf[node];
      if (statusCounts[3][node] || wholes.has(node)) continue;
      const parts = partCount == 1 ? "in one class" : `${partCount} of its ${partCount} parts are here`;
      wholes.set(node, [1, kind, `1 of 1 functions ${words.found.replace("{name}", name)}, ${parts}. ${words.place.replace("{place}", file + ":" + line)}`, "", []]);
    }
    return wholes;
  }
  function collectFoundData() {
    const byKey = methodPlaces();
    const finds = [];
    for (const sign of DT.fg || []) {
      const files = foundFiles(sign);
      if (isDescribedFind(sign, files)) continue;
      const methodPositions = new Set(),
        partsAt = new Map();
      for (const [m, parts] of sign[5] || []) {
        const classIndex = DT.m[m]?.[0];
        if (classIndex !== undefined && DT.cls[classIndex]) {
          const pos = byKey.get(DT.cls[classIndex][0] + "\n" + DT.m[m][1] + "\n" + DT.files[DT.cls[classIndex][1]]);
          if (pos !== undefined) {
            methodPositions.add(pos);
            partsAt.set(pos, parts);
          }
        }
      }
      if (!methodPositions.size)
        model.methods.forEach((m, pos) => {
          if (m[2] == sign[2]) methodPositions.add(pos);
        }); // nothing of the find is a method of the data: mark by its first file
      finds.push({ kind: sign[0], name: sign[1], place: `${sign[2]}:${sign[3]}`, sign, files, methodPositions, partsAt, largestNode: -1 });
    }
    const circles = [];
    for (let n = model.methodTreeEnd; n < nodeCount; n++) {
      const q = patternOfNode(n);
      if (!q || q[0] != 1 || q[5]) continue;
      const files = criteriaFiles(n, q);
      if (isDescribedFind([q[1]], files)) continue;
      const methodPositions = new Set(actionsIn(n).map(a => model.actions[a][0]));
      circles.push({
        kind: q[1],
        name: nodeInfo(n).t,
        description: q[2] || "",
        weight: weight[n],
        node: n,
        largestNode: n,
        files,
        methodPositions,
      });
    }
    return buildFoundList(finds, circles);
  }
  function selectTab(name) {
    for (const x of element("tabs").children) x.setAttribute("aria-selected", x.dataset.t == name);
    for (const t of ["logic", "pats", "found"]) element(t).hidden = name != t;
  }
  function foundRow(entry, idx) {
    const shown = entry.files.slice(0, entry.files.length > 6 ? 5 : entry.files.length),
      rest = entry.files.slice(shown.length),
      entryHtml = f => `${fileLink(f.path, f.path.split("/").at(-1))}${f.line ? `:${f.line}` : ""}${roleName(f.role)}`;
    return `<li class="found-row"><button data-find="${idx}" aria-pressed="false"><b>${escapeHtml(entry.name)}</b></button><span class="found-files">${shown.map(entryHtml).join(", ")}</span>${rest.length ? `<details class="found-more"><summary>${formatNumber(rest.length)} ${analyzerText.more}</summary><span class="found-files">${rest.map(entryHtml).join(", ")}</span></details>` : ""}</li>`;
  }
  function renderFound() {
    const groups = collectFoundData();
    foundGroups = groups;
    foundKinds = new Set(groups.map(g => g.kind));
    foundFlat = [];
    const total = groups.reduce((s, g) => s + g.entries.length, 0),
      tab = root.querySelector('#tabs [data-t="found"]');
    if (!total) {
      tab.hidden = true;
      element("found").hidden = true;
      foundDefaulted = true;
      return;
    }
    tab.hidden = false;
    tab.textContent = `${analyzerText.found} ${formatNumber(total)}`;
    let html = "";
    for (const g of groups) {
      html += `<h2>${icon}${patternName(g.kind)}<span class="mid">${plural(g.entries.length, analyzerText.find)}</span></h2><ul>`;
      for (const e of g.entries) {
        foundFlat.push(e);
        html += foundRow(e, foundFlat.length - 1);
      }
      html += "</ul>";
    }
    element("found").innerHTML = html;
    if (!foundDefaulted) {
      foundDefaulted = true;
      selectTab("found");
    }
  }
  // every circle on the screen that holds one of the functions of these finds
  function circlesOfFinds(entries) {
    const present = withNested(circles),
      found = new Set();
    for (const entry of entries)
      for (const pos of entry.methodPositions)
        for (const action of methodActionsByPosition.get(pos) || [])
          for (let u = parentOf[action]; u >= 0; u = parentOf[u]) if (present.has(u)) found.add(u);
    return found;
  }
  function markFind(entry) {
    marked = circlesOfFinds([entry]);
    markedFind = entry.index;
    requestDraw();
  }
  // the finds under the pointer: one row, or all rows of a heading
  function pointAtFinds(target) {
    const row = target && target.closest(".found-row"),
      heading = target && target.closest("h2"),
      rows = row ? [row] : heading ? heading.nextElementSibling.querySelectorAll(".found-row") : [],
      finds = [...rows].map(x => foundFlat[+x.querySelector("[data-find]").dataset.find]);
    if (finds.length == pointedFinds.length && finds.every((x, i) => x == pointedFinds[i])) return;
    pointedFinds = finds;
    pointed = circlesOfFinds(finds);
    requestDraw();
  }
  // what one colour of a bar means here: its size, and for green every pattern with the sign that proved it
  function hintHtml(status, node) {
    const part = statusCounts[status][node];
    if (!part) return `<p>${analyzerText.noneHere}</p>`;
    const finds = status ? [] : findsOfCircle(node).map(i => foundFlat[i]),
      proof = entry => {
        const sign = entry.sign && DT.pj.signs.find(x => x.kind == entry.kind);
        return sign ? analyzerText.exactSign + sign.say : analyzerText.byLikeness + entry.description;
      },
      title = entry => {
        const kind = patternName(entry.kind);
        if (!entry.partsAt?.size) return kind;
        return isPiece(node) ? analyzerText.pieceShare(kind) : analyzerText.partsShare(kind, partsHere(entry, actionsIn(node)), entry.sign[4]);
      };
    return `${finds.length ? "" : `<p>${analyzerText.statusHints[status]}</p>`}${finds
      .slice(0, hintLimit)
      .map(x => `<p><b>${title(x)}: ${escapeHtml(x.name)}</b><br>${escapeHtml(proof(x))}.</p>`)
      .join("")}${finds.length > hintLimit ? `<p>${formatNumber(finds.length - hintLimit)} ${analyzerText.more}</p>` : ""}<p class="mid">${analyzerText.shareOf(Math.round((100 * part) / weight[node]), formatNumber(part), formatNumber(weight[node]), node == nodeCount - 1)}</p>`;
  }
  function pointAtHint(target) {
    const hint = element("hint"),
      at = target && target.closest("[data-hint]");
    hint.hidden = !at;
    if (!at) return;
    hint.innerHTML = hintHtml(+at.dataset.hint, +at.dataset.of);
    const place = at.getBoundingClientRect(),
      size = hint.getBoundingClientRect(),
      below = place.bottom + 8;
    hint.style.left = Math.max(8, Math.min(place.left, innerWidth - size.width - 8)) + "px";
    hint.style.top = (below + size.height > innerHeight ? Math.max(8, place.top - size.height - 8) : below) + "px";
  }
  root.addEventListener("pointerover", e => pointAtHint(e.target));
  root.addEventListener("pointerleave", () => pointAtHint(null));
  root.addEventListener("scroll", () => pointAtHint(null), true);
  // the finds with a function in this circle, by their place in the list
  function findsOfCircle(node) {
    if (node < 0) return [];
    const methods = new Set(actionsIn(node).map(a => model.actions[a][0]));
    return foundFlat.flatMap((entry, i) => ([...entry.methodPositions].some(pos => methods.has(pos)) ? [i] : []));
  }
  // the way back: the circle under the mouse lights the names of its finds in the list
  function lightFinds(node) {
    const list = element("found"),
      finds = new Set(list.hidden ? [] : findsOfCircle(node)),
      lit = [];
    for (const b of list.querySelectorAll("[data-find]")) {
      const row = b.closest(".found-row"),
        on = finds.has(+b.dataset.find);
      row.classList.toggle("lit", on);
      if (on) lit.push(row);
    }
    for (const h of list.querySelectorAll("h2")) h.classList.toggle("lit", !!h.nextElementSibling.querySelector(".lit"));
    // a long list comes to the first of them, when none is in sight
    const box = list.getBoundingClientRect(),
      seen = row => row.getBoundingClientRect().top >= box.top + 36 && row.getBoundingClientRect().bottom <= Math.min(box.bottom, innerHeight);
    if (lit.length && list.scrollHeight > list.clientHeight && !lit.some(seen)) lit[0].scrollIntoView({ block: "nearest" });
  }
  // a finger has no hover: its touch would leave the picture dim
  element("found").onpointerover = e => e.pointerType == "mouse" && pointAtFinds(e.target);
  element("found").onpointerleave = () => pointAtFinds(null);
  element("found").addEventListener("focusin", e => e.target.matches(":focus-visible") && pointAtFinds(e.target));
  element("found").addEventListener("focusout", () => pointAtFinds(null));
  // A circle without a name of its own that lies in the methods of one find: that find and
  // the number of different parts here. A method that carries all parts proves no choice.
  // a circle smaller than one function holds no part of its own
  function isPiece(n) {
    return n < model.methodTreeEnd && weight[n] < model.methodWeights[model.actions[actionsIn(n)[0]][0]];
  }
  // how many parts of a find these actions hold; a function that holds them all is the place that uses them,
  // unless no function of the find holds a part of its own
  function partsHere(entry, actions) {
    const isOwn = parts => parts.length < entry.sign[4] || parts.length == 1,
      divided = [...entry.partsAt.values()].some(isOwn),
      here = new Set();
    for (const a of actions) {
      const parts = entry.partsAt.get(model.actions[a][0]);
      if (parts && (!divided || isOwn(parts))) for (const part of parts) here.add(part);
    }
    return here.size;
  }
  // the circle is green only when that colour wins over the others
  const isGreen = n => [3, 4, 0, 1, 2].reduce((best, i) => (statusCounts[i][n] > statusCounts[best][n] ? i : best)) == 0;
  function partOfFind(n) {
    const q = patternOfNode(n);
    if ((q && q[1]) || isDescribed(n) || !isGreen(n)) return null;
    let u = parentOf[n];
    while (u >= 0 && !hasPattern(u)) u = parentOf[u];
    if (u >= 0 && describedStatus(u) == 3) return null;
    const actions = actionsIn(n),
      total = weight[n];
    let answer = null,
      most = 0;
    // one function may belong to two finds: the one this circle joins further on the slider wins, then the bigger share
    for (const entry of foundFlat) {
      if (!entry.sign) continue;
      let count = 0;
      for (const a of actions) if (entry.methodPositions.has(model.actions[a][0])) count++;
      if (count < DT.pj.share * total) continue;
      if (u >= 0 && patternOfNode(u)?.[1] == entry.kind) count += total;
      if (count > most) [answer, most] = [entry, count];
    }
    if (!answer) return null;
    return { entry: answer, parts: partsHere(answer, actions), piece: isPiece(n) };
  }
  // the circle that carries the find's name with the most of its parts; among equal ones the smallest
  function namedCircle(entry) {
    let bestParts = -1,
      bestWeight = Infinity,
      target = -1;
    for (let n = 0; n < nodeCount; n++) {
      const q = patternOfNode(n);
      if (!q || q[0] != 1 || q[1] != entry.sign[0] || !q[2] || !q[2].includes(entry.place)) continue;
      const m = /(\d+) of its \d+ parts are here/.exec(q[2]);
      const parts = m ? +m[1] : q[2].includes("in one class") ? 1 : 0;
      if (parts > bestParts || (parts == bestParts && weight[n] < bestWeight)) {
        bestParts = parts;
        bestWeight = weight[n];
        target = n;
      }
    }
    return target;
  }
  // move the slider to the cut where this circle stands alone, and choose it. The step stays fine
  // until the reader moves the slider: a coarse one would round to a cut without the circle
  function standAlone(n) {
    const z = element("z");
    z.step = "0.001";
    z.value = sliderForPieces(n >= actionCount ? nodeCount - n : actionCount);
    updateLevel();
    selected = n;
    if (!circles.has(n)) {
      let u = n;
      while (u >= 0 && !circles.has(u)) u = parentOf[u];
      if (u >= 0) selected = u;
    }
  }
  element("z").onpointerdown = element("z").onkeydown = () => (element("z").step = "0.5");
  // open the circle that carries the name of the find, moving the slider only for that
  function openFindCircle(entry) {
    let target = entry.largestNode || -1;
    if (target < 0 && entry.sign) target = namedCircle(entry);
    if (target < 0) return entry.sign && showFind(entry);
    if (previousLevel == null) previousLevel = +element("z").value;
    // move the slider to the cut where the circle first appears, then select it: the same
    // way a canvas click finds it already drawn, with the flight starting from there
    standAlone(target);
    revealBox();
    showPanel();
    requestDraw();
  }
  // a find whose parts share no circle, or hold no logic at all, has a page too: what it is, and its files
  function showFind(entry) {
    const { sign, kind } = entry,
      files = foundFiles(sign),
      found = new Map(files.map(f => [f.path, ""])),
      roles = new Map(files.map(f => [f.path, f.role])),
      words = DT.pw?.[kind] || {},
      text = (DT.pj.signs || []).find(s => s.kind == kind);
    readTypes();
    let rows = onePart(kind)
      ? gatheredFiles([...found.keys()], [...found.keys()], words.variant)
      : architectureOf({ types: typesWithPaths, members: sign[6].filter(p => typeof p == "number"), choice: choiceOf(sign), all: DT.files, copyWord: DT.prov.length ? copyWord : "folder" });
    if (onePart(kind) && !rows.some(row => row.state)) rows = null;
    for (const row of rows || []) row.word = words[row.role == "next" ? "variant" : row.role];
    selected = pinned = -1;
    flightTarget = 1;
    const panel = element("a");
    delete panel.dataset.n;
    panel.innerHTML =
      `<div class="az-top"><button class="az-back plain" data-close title="${analyzerText.back}" aria-label="${analyzerText.back}">${icon}</button><div><h2>${escapeHtml(entry.name)}</h2><p class="mid">${plural(sign[4], "part")}, ${plural(found.size, analyzerText.file)}</p></div></div>` +
      `<div class="az-body"><section><div class="pt"><p class="new">${analyzerText.notDescribed}</p><strong>${icon}${googleLink(patternName(kind))}</strong><p class="mid">${escapeHtml(model.patternDescriptions[kind] || "")}</p>${text ? `<p>${escapeHtml(text.place.replace("{place}", sign[2] + ":" + sign[3]))}.</p>` : ""}</div></section>` +
      `<section>${switchBox(treeNow(found, roles, rows || []), rows ? proposedTree(rows) : "", rows ? analyzerText.proposedHint : analyzerText.standWell)}</section></div>`;
    panel.classList.add("open");
    layTrees();
    shownFind = entry;
    requestDraw();
  }
  // a design pattern of pictures or tables of words has no logic, so no circle: its page shows what it is and its files
  function showFilesOnly(name) {
    const design = DT.lk.g.findIndex(one => one[0] == name),
      withLogic = new Set(DT.m.map(m => DT.files[DT.cls[m[0]][1]])),
      found = new Map((DT.lk.fd[design] || []).flatMap(([copy, files]) => files.map(i => [DT.lk.fs[i], copy])));
    if (design < 0 || [...found.keys()].some(path => withLogic.has(path))) return false;
    const [, description, , kind, copies] = DT.lk.g[design],
      pattern = [];
    pattern[5] = name;
    pattern[6] = copies;
    const known = kind == "Custom" ? customMark : `<strong>${options.icons?.standard || icon}${googleLink(kind)}</strong>`,
      title = name.charAt(0).toUpperCase() + name.slice(1).replace(/_/g, " ");
    selected = pinned = -1;
    flightTarget = 1;
    const panel = element("a");
    delete panel.dataset.n;
    panel.innerHTML =
      `<div class="az-top"><button class="az-back plain" data-close title="${analyzerText.back}" aria-label="${analyzerText.back}">${options.iconOf(name)}</button><div><h2>${escapeHtml(title)}</h2><p>${escapeHtml(description)}${/[.!?]$/.test(description) ? "" : "."}</p><p class="mid">${plural(found.size, analyzerText.file)}</p></div></div>` +
      `<div class="az-body"><section><div class="pt">${describedBox(pattern)}${known}<p>${analyzerText.noCode}</p></div>${options.yaml ? options.yaml(name, true) : ""}</section>` +
      `<section><h3>${analyzerText.filesTree}</h3>${fileTree(found, writtenRoles(pattern))}</section></div>`;
    panel.classList.add("open");
    if (model.methods.length) requestDraw();
    return true;
  }
  // open the circle of a design pattern .lekalo14 describes, by its name; before the first count the name waits
  let waitingDesign = null;
  root.openDesign = name => {
    waitingDesign = name;
    if (showFilesOnly(name)) {
      if (model.methods.length) waitingDesign = null;
      return;
    }
    if (!model.methods.length) return;
    waitingDesign = null;
    let target = describedCircle(name);
    if (target < 0) {
      // no circle bears the name: the smallest one that holds all its logic
      const design = DT.lk.g.findIndex(one => one[0] == name),
        files = new Set((DT.lk.fd[design] || []).flatMap(([, list]) => list.map(i => DT.lk.fs[i]))),
        ours = i => files.has(model.methods[model.actions[i][0]][2]),
        own = model.actions.map((_, i) => i).filter(ours);
      if (!own.length) return;
      for (target = parentOf[own[0]]; parentOf[target] >= 0 && actionsIn(target).filter(ours).length < own.length;) target = parentOf[target];
    }
    if (previousLevel == null) previousLevel = +element("z").value;
    standAlone(target);
    revealBox();
    showPanel();
    requestDraw();
  };
  element("found").onclick = e => {
    const b = e.target.closest("[data-find]");
    if (!b) return;
    const entry = foundFlat[+b.dataset.find];
    if (!entry) return;
    entry.index = +b.dataset.find;
    if (markedFind == entry.index) {
      marked = new Set();
      markedFind = -1;
      for (const x of element("found").querySelectorAll("[data-find]")) x.setAttribute("aria-pressed", "false");
      if (selected >= 0 || shownFind) closeDetails();
      requestDraw();
      return;
    }
    openFound(entry);
  };
  // mark the row of a find and open the circle that carries its name
  function openFound(entry) {
    const index = foundFlat.indexOf(entry);
    if (index < 0) return;
    entry.index = index;
    for (const x of element("found").querySelectorAll("[data-find]")) x.setAttribute("aria-pressed", +x.dataset.find == index);
    openFindCircle(entry);
    markFind(entry);
  }
  // a pattern made of patterns, or a circle with patterns inside: the files of every one of them, under its name
  function proposedBlocks(n) {
    const pattern = patternOfNode(n),
      inside = pattern ? (pattern[0] == 4 && !pattern[5] ? pattern[4] : []) : patternsInside(n).slice(0, insideLimit);
    if (!inside.length || mostlyDescribed(n)) return null;
    const blocks = new Map();
    for (const b of inside) {
      const rows = proposedFiles(b);
      if (!rows) continue;
      // the same files in two patterns are shown once, with the roles of both
      const key = rows.map(r => r.path).join(),
        same = blocks.get(key),
        name = patternName(patternOfNode(b)[1]);
      if (!same) blocks.set(key, { names: [name], title: nodeInfo(b).t, rows });
      else if (!same.names.includes(name)) {
        same.names.push(name);
        rows.forEach((r, i) => (same.rows[i].word = [...new Set([same.rows[i].word, r.word].filter(Boolean))].join(", ")));
      }
    }
    return blocks.size ? [...blocks.values()] : null;
  }
  // every found pattern has an answer: a pattern of one participant is gathered in one folder, any other
  // for which nothing better is known stays as it is; an empty list says that the files stand well
  function gatheredRows(n, found) {
    const part = partOfFind(n),
      pattern = patternOfNode(n),
      kind = part ? part.entry.sign[0] : pattern && !pattern[5] && pattern[0] == 1 ? pattern[1] : "";
    if (!kind) return null;
    const words = DT.pw?.[kind] || {},
      sign = part ? part.entry.sign : (DT.fg || []).find(g => g[0] == kind && pattern[2].includes(`${g[2]}:${g[3]}`)),
      roles = sign ? foundFiles(sign).map(f => f.path) : [...found.keys()];
    if (!roles.length || !words.variant || (sign && !onePart(kind))) return [];
    const rows = gatheredFiles([...found.keys()].filter(path => roles.includes(path)), roles, words.variant);
    for (const row of rows) row.word = words.variant;
    return rows.some(row => row.state) ? rows : [];
  }
  // the tree of today shows every file the proposed one speaks of, also one whose code lies in another circle
  function treeNow(found, roles, rows) {
    const files = new Map(found),
      names = new Map(roles);
    for (const row of rows) {
      if (row.role == "next" || row.state == "new") continue;
      for (const path of row.files || [row.from || row.path]) {
        if (files.has(path)) continue;
        files.set(path, model.methods.find(method => method[2] == path)?.[3] || "");
        if (row.word && !names.has(path)) names.set(path, row.word);
      }
    }
    return fileTree(files, names);
  }
  function filesBox(n, found) {
    const gathered = gatheredRows(n, found),
      single = gathered && onePart(partOfFind(n)?.entry.sign[0] || patternOfNode(n)?.[1]),
      better = single ? null : proposedFiles(n),
      rows = better || (gathered?.length ? gathered : null),
      blocks = rows || single ? null : proposedBlocks(n);
    const now = treeNow(found, rolesToday(n, found), rows || (blocks || []).flatMap(b => b.rows));
    if (!rows && !blocks) return gathered ? switchBox(now, "", analyzerText.standWell) : `<h3>${analyzerText.filesTree}</h3>${now}`;
    return switchBox(now, rows ? proposedTree(rows) : blocks.map(b => `${blocks.length > 1 ? `<h4>${icon}${b.names.join(" + ")} <span class="mid">${escapeHtml(b.title)}</span></h4>` : ""}${proposedTree(b.rows)}`).join(""), analyzerText.proposedHint);
  }
  // The files of today; the button Proposed stays pressed and puts the proposed tree beside them, pressed again it
  // takes it away. Files that stand well have one tree and a line that says so: the proposed one would be the same
  function switchBox(now, proposed, hint) {
    const button = (on, text) => `<button data-proposed="${on ? 1 : ""}" aria-pressed="${showProposed == on}">${text}</button>`,
      buttons = `<div role="group">${button(false, analyzerText.now)}${button(true, analyzerText.proposed)}</div>`,
      head = (text, ...more) => `<div class="switch"><h3>${text}</h3>${more.join("")}</div>`,
      note = `<p class="mid">${hint}</p>`;
    if (!showProposed) return head(analyzerText.filesTree, buttons) + now;
    if (!proposed) return head(analyzerText.filesTree, note, buttons) + now;
    return `<div class="trees"><div>${head(analyzerText.filesNow)}${now}</div><div class="next">${head(analyzerText.filesProposed, note, buttons)}${proposed}</div></div>`;
  }
  // the trees stand side by side and take the room of the columns beside them, those stand as thin bars at the left;
  // only on a narrow screen one tree stands under the other
  function layTrees() {
    const body = element("a").querySelector(".az-body");
    if (!body || !body.querySelector(".trees")) return;
    body.classList.remove("tight");
    body.classList.toggle("beside", body.clientWidth >= 900);
    if (body.scrollWidth > body.clientWidth + 1) body.classList.add("tight");
  }
  // the columns shrink to the left into bars, the bars open again into columns
  function slideColumns(change) {
    const parts = () => {
        const body = element("a").querySelector(".az-body");
        return { body, bars: body.classList.contains("beside"), sections: [...body.children] };
      },
      before = parts(),
      places = before.sections.map(section => section.getBoundingClientRect());
    change();
    const after = parts();
    if (before.bars == after.bars || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const timing = { duration: 460, easing: "cubic-bezier(.4, 0, .2, 1)" },
      last = after.sections.length - 1,
      ends = after.sections.map(section => section.getBoundingClientRect());
    after.body.classList.add("sliding");
    // a column rolls up with its text as it is; only a narrow strip changes to the colour of its bar
    const moves = after.sections.flatMap((section, i) => {
      const was = places[i],
        is = ends[i];
      if (i == last)
        return section.animate(after.bars ? { clipPath: [`inset(-10px -10px -10px ${Math.max(0, was.left - is.left)}px)`, "inset(-10px)"] } : { opacity: [0, 1] }, timing);
      section.classList.add("bar");
      section.style.setProperty("--full", `${Math.max(was.width, is.width)}px`);
      const colour = getComputedStyle(section).backgroundColor,
        clear = "transparent",
        change = after.bars ? [0, 0.7, 0.88, 1] : [0, 0.12, 0.3, 1],
        size = one => ({ width: `${one.width}px`, height: `${one.height}px` });
      return [
        section.animate([{ ...size(was), transform: `translateX(${was.left - is.left}px)` }, { ...size(is), transform: "none" }], timing),
        section.animate({ backgroundColor: after.bars ? [clear, clear, colour, colour] : [colour, colour, clear, clear], offset: change }, timing.duration),
        ...[...section.children].map(child => child.animate({ opacity: after.bars ? [1, 1, 0, 0] : [0, 0, 1, 1], offset: change }, timing.duration)),
      ];
    });
    Promise.allSettled(moves.map(move => move.finished)).then(() => {
      after.body.classList.remove("sliding");
      for (const section of after.sections) section.classList.remove("bar");
    });
  }
  // a pattern whose only role is its own name, such as Page Controller
  function onePart(kind) {
    return Object.keys(DT.pw?.[kind] || {}).join() == "variant";
  }
  // where the path has {provider}, the name of the provider stands for the whole file
  const copyOf = (path, place) => path.split("/")[place.split("/").findIndex(part => part.startsWith("{"))] || path;
  function proposedTree(rows) {
    const words = new Map();
    // one file may play several roles
    for (const row of rows) words.set(row.path, [...new Set([...(words.get(row.path) || []), row.word].filter(Boolean))]);
    const roles = new Map([...words].map(([path, names]) => [path, names.join(", ")]));
    return fileTree(new Map(rows.map(row => [row.path, ""])), roles, new Map(rows.map(row => [row.path, row])));
  }
  // what .lekalo14 says stands first, what the analyzer sees in the same place follows
  function describedBox(pattern) {
    if (!pattern[5]) return "";
    const what = pattern[6] ? analyzerText.yourDesignPattern : analyzerText.yourPattern,
      copies = pattern[6] ? ", " + plural(pattern[6], ...analyzerText.copies.split("|")) : "";
    return `<p class="own${pattern[6] ? "" : " files"}">${what} ${options.pattern ? options.pattern(pattern[5], !!pattern[6]) : `<b>${escapeHtml(pattern[5])}</b>`}${copies}</p>${pattern[1] && patternName(pattern[1]) != "Custom" ? `<p class="mid">${analyzerText.looksLike}</p>` : ""}`;
  }
  // the lines of .lekalo14 that describe this pattern, the same block its own page opens with
  function yamlBox(n) {
    const pattern = patternOfNode(n);
    return isDescribed(n) && options.yaml ? options.yaml(pattern[5], !!pattern[6]) : "";
  }
  function criteriaChart(n) {
    const c = {};
    for (const i of actionsIn(n)) c[model.actions[i][1]] = (c[model.actions[i][1]] || 0) + 1;
    const L = Object.entries(c).sort((a, b) => b[1] - a[1]);
    return `<div class="cr">${L.map(([i, v]) => `<span>${escapeHtml(model.criteria[i][0])}</span><i style="width:${(100 * v) / L[0][1]}%"></i><span>${formatNumber(v)}</span>`).join("")}</div>`;
  }
  element("a").addEventListener("click", e => {
    if (e.target.closest("[data-close]")) {
      closeDetails();
      canvas.focus({ preventScroll: true });
      return;
    }
    const open = e.target.closest("[data-find-open]");
    if (open) {
      const entry = foundFlat[+open.dataset.findOpen];
      if (entry) openFound(entry);
      return;
    }
    const files = e.target.closest("[data-proposed]");
    if (files) {
      showProposed = !!files.dataset.proposed && !showProposed;
      slideColumns(() => (shownFind ? showFind(shownFind) : showPanel()));
      element("a").querySelector(`[data-proposed="${files.dataset.proposed}"]`).focus({ preventScroll: true });
      return;
    }
    // only a button of a part: the panel itself also carries data-n
    const b = e.target.closest("button[data-n]");
    if (!b) return;
    if (previousLevel == null) previousLevel = element("z").value;
    standAlone(+b.dataset.n);
    showPanel();
    requestDraw();
  });
  const circleAt = e => {
    const b = canvas.getBoundingClientRect(),
      x = e.clientX - b.left,
      y = e.clientY - b.top;
    let o = -1,
      m = 1e9;
    for (const [n, d] of circles) {
      const z = Math.hypot(d.x - x, d.y - y) - d.r;
      if (z < 3 && z < m) {
        m = z;
        o = n;
      }
    }
    for (let shell = circles.get(o); shell && isShell(o, shell);) {
      const v = shell.inner.find(v => {
        const c = nestedCircle(shell, v);
        return Math.hypot(c.x - x, c.y - y) < c.r;
      });
      if (!v) break;
      o = v.node;
      shell = nestedCircle(shell, v);
    }
    return o;
  };
  canvas.onclick = e => {
    const n = flight > 0 ? -1 : circleAt(e);
    if (flight > 0 || n < 0) {
      if (selected >= 0) closeDetails();
      return;
    }
    selected = n;
    revealBox();
    showPanel();
    requestDraw();
  };
  canvas.onpointermove = e => {
    const n = flight > 0 ? -1 : circleAt(e);
    if (n != hovered) {
      hovered = n;
      if (e.pointerType == "mouse") lightFinds(n);
      canvas.title =
        n < 0
          ? ""
          : (hasPattern(n) && patternOfNode(n)[1] ? patternName(patternOfNode(n)[1]) + ". " : "") +
            nodeInfo(n).t +
            ": " +
            nodeInfo(n).d;
      requestDraw();
    }
  };
  canvas.onpointerleave = () => {
    hovered = -1;
    lightFinds(-1);
    requestDraw();
  };

  // criteria column
  const criteriaList = element("list"),
    rows = {},
    languageCount = Object.keys(DT.langs).length,
    languageIcon = c =>
      c[5].length > 3
        ? `<span class="g g-web" role="img" aria-label="${analyzerText.webFrameworks}"></span>`
        : c[5].length
          ? c[5].map(l => `<span class="g g-${l}" role="img" aria-label="${escapeHtml(DT.adds[l].title)}"></span>`).join("")
          : c[4].length == languageCount
            ? `<span class="g g-all" role="img" aria-label="${analyzerText.everyLanguage}"></span>`
            : (c[4].length > 4
                ? `<span class="g g-all" role="img" aria-label="${analyzerText.everyLanguage}"></span><em>${analyzerText.except}</em>`
                : "") +
              (c[4].length > 4 ? Object.keys(DT.langs).filter(l => !c[4].includes(l)) : c[4])
                .map(l => `<span class="g g-${l}" role="img" aria-label="${escapeHtml(DT.langs[l])}"></span>`)
                .join("");
  for (const criterion of criteria) {
    const index = criterionIndex[criterion[0]],
      button = document.createElement("button");
    button.className = "k";
    button.dataset.c = criterion[0];
    button.setAttribute("role", "switch");
    button.title =
      criterion[1] +
      ": " +
      criterion[3] +
      "\n" +
      (criterion[5].length
        ? analyzerText.addonsPrefix + criterion[5].map(l => DT.adds[l].title).join(", ")
        : criterion[4].length == languageCount
          ? analyzerText.inEveryLanguage
          : analyzerText.inPrefix + criterion[4].map(l => DT.langs[l]).join(", "));
    button.innerHTML = `<b>${escapeHtml(criterion[1])}</b><span class="s">${criterion[4].length == languageCount || criterion[5].length ? escapeHtml(criterion[3]) : ``}</span><span class="gs">${languageIcon(criterion)}</span><span class="n">${hitCounts[index] ? formatNumber(hitCounts[index]) : "0"}</span><i></i>`;
    rows[criterion[0]] = button;
  }
  const capitalized = s => s.charAt(0).toUpperCase() + s.slice(1);
  // one line drawing for every group of criteria, on a 20 by 20 field
  const groupIcons = {
    Decisions: "M10 18v-6M10 12 4 6M10 12l6-6M4 10V6h4M12 6h4v4",
    Repetition: "M4 9a6 6 0 0 1 10.500-3L17 8.500M17 4v4.500h-4.500M16 11a6 6 0 0 1-10.500 3L3 11.500M3 16v-4.500h4.500",
    Data: "M3.500 5c0-1.700 3-2.500 6.500-2.500s6.500.8 6.500 2.500-3 2.500-6.500 2.500S3.500 6.700 3.500 5zM3.500 5v10c0 1.700 3 2.500 6.500 2.500s6.500-.8 6.500-2.500V5M3.500 10c0 1.700 3 2.500 6.500 2.500s6.500-.8 6.500-2.500",
    Errors: "M10 3 18 17H2zM10 8v4M10 14.300v.2",
    "Outside world":
      "M10 2.500a7.500 7.500 0 1 0 0 15 7.500 7.500 0 0 0 0-15zM2.500 10h15M10 2.500c5 5 5 10 0 15M10 2.500c-5 5-5 10 0 15",
    "Domain logic": "M3 7h14v10H3zM7 7V4h6v3M3 11.500h14",
    Security: "M10 2.500 16.500 5v5c0 4-2.700 6.500-6.500 7.500C6.200 16.500 3.500 14 3.500 10V5zM7.200 10l2 2 3.600-4",
    "Code structure": "M7.500 2.500h5v4h-5zM2.500 13.500h5v4h-5zM12.500 13.500h5v4h-5zM10 6.500V10M5 13.500V10h10v3.500",
    Concurrency: "M6 3v14M3.500 14.500 6 17l2.500-2.500M14 17V3M11.500 5.500 14 3l2.500 2.500",
    Interface: "M2.500 4h15v12h-15zM2.500 8h15M5 6h.1M7.200 6h.1",
    Web: "M7 6 3 10l4 4M13 6l4 4-4 4M11.300 4.500 8.700 15.500",
  };
  const groupIcon = t =>
    `<svg viewBox="0 0 20 20" aria-hidden="true"><path d="${groupIcons[t] || "M5 10h10M10 2.500a7.500 7.500 0 1 0 0 15 7.500 7.500 0 0 0 0-15z"}"/></svg>`;
  const groupHeading = (t, x) => {
    const h = document.createElement("h2");
    h.innerHTML = `${x == null ? groupIcon(t) : `<span class="g g-${language}"></span>`}${escapeHtml(t)}${x == null ? "" : `<span class="mid">${escapeHtml(x)}</span>`}`;
    return h;
  };
  // the switched-on criteria stand on top, the rest go back to their groups
  function renderCriteria(hit) {
    const old = {},
      top = criteriaList.scrollTop,
      box = criteriaList.getBoundingClientRect(),
      foc = document.activeElement && document.activeElement.dataset.c;
    let anc = null;
    for (const [c, b] of Object.entries(rows))
      if (b.isConnected) {
        const y = b.getBoundingClientRect().top;
        old[c] = y;
        if (hit && top > 0 && c != hit && y >= box.top + 40 && (!anc || y < anc[1])) anc = [c, y];
      }
    const on = criteria
        .filter(c => criterionSet.includes(c[0]))
        .sort((a, b) => hitCounts[criterionIndex[b[0]]] - hitCounts[criterionIndex[a[0]]]),
      off = criteria.filter(c => !criterionSet.includes(c[0])),
      none = off.filter(c => !hitCounts[criterionIndex[c[0]]]),
      out = [
        groupHeading(
          capitalized(
            (isReadySet() ? "" : analyzerText.ownSetFrom) +
              [DT.langs[language], ...addons.map(a => DT.adds[a].title)].join(" + "),
          ),
          on.length + analyzerText.onSuffix,
        ),
        ...on.map(c => rows[c[0]]),
      ];
    for (const g of new Set(criteria.map(c => c[2]))) {
      const l = off.filter(c => c[2] == g && hitCounts[criterionIndex[c[0]]]);
      if (l.length) out.push(groupHeading(g), ...l.map(c => rows[c[0]]));
    }
    if (none.length) out.push(groupHeading(analyzerText.notMet), ...none.map(c => rows[c[0]]));
    for (const c of criteria) rows[c[0]].setAttribute("aria-checked", criterionSet.includes(c[0]));
    criteriaList.replaceChildren(...out);
    criteriaList.scrollTop = hit ? top : 0;
    if (anc) criteriaList.scrollTop += rows[anc[0]].getBoundingClientRect().top - anc[1];
    if (foc) rows[foc].focus({ preventScroll: true });
    if (!reducedMotion)
      for (const [c, button] of Object.entries(rows)) {
        const shift = old[c] === undefined ? 0 : old[c] - button.getBoundingClientRect().top;
        if (Math.abs(shift) < 1) continue;
        if (c == hit)
          button.animate(
            [
              { transform: `translateY(${shift}px)`, background: "var(--az-hit)", position: "relative", zIndex: 1 },
              { transform: "none", background: "var(--az-hit)", position: "relative", zIndex: 1, offset: 0.45 },
              { background: "var(--paper)" },
            ],
            { duration: 900, easing: "ease-out" },
          );
        else
          button.animate([{ transform: `translateY(${shift}px)` }, { transform: "none" }], { duration: 260, easing: "ease-out" });
      }
    const al = Object.entries(DT.adds).filter(a => a[1].lang == language);
    element("adds").innerHTML = al.length
      ? al
          .map(
            ([k, a]) =>
              `<button id="add-${k}" data-a="${k}" aria-pressed="${addons.includes(k)}" title="${DT.found.includes(k) ? analyzerText.foundInProject : analyzerText.addCriteriaOf + escapeHtml(a.title)}"><span class="g g-${k}"></span>${escapeHtml(a.title)}</button>`,
          )
          .join("")
      : `${analyzerText.noAddonsFor}${escapeHtml(DT.langs[language])}${analyzerText.yet}`;
    element("langs").innerHTML = Object.entries(DT.langs)
      .map(([k, v]) => {
        const { files, missing } = languages[k] || {},
          mine = k == language,
          own = mine && !isReadySet(),
          count = files ? plural(files, analyzerText.file) : missing || analyzerText.noFilesOf.replace("{language}", v);
        return `<button id="lang-${k}" data-l="${k}"${files ? "" : ' aria-disabled="true"'} aria-pressed="${mine && !own}" class="${own ? "was" : ""}" title="${escapeHtml(`${v}: ${own ? analyzerText.backToReadySet : count}`)}" aria-label="${escapeHtml(v)}"><span class="g g-${k}"></span></button>`;
      })
      .join("");
  }
  element("adds").onclick = e => {
    const b = e.target.closest("[data-a]");
    if (!b) return;
    const a = b.dataset.a;
    if (addons.includes(a)) {
      addons = addons.filter(x => x != a);
      const keep = new Set(fullSet(addons));
      changeSet(criterionSet.filter(i => keep.has(i) || !DT.adds[a].set.includes(i)));
    } else {
      addons = [...addons, a];
      changeSet([...new Set([...criterionSet, ...DT.adds[a].set])]);
    }
    element("add-" + a).focus();
  };
  criteriaList.onclick = e => {
    const b = e.target.closest(".k");
    if (b) {
      const i = b.dataset.c;
      changeSet(criterionSet.includes(i) ? criterionSet.filter(x => x != i) : [...criterionSet, i], i);
    }
  };
  element("langs").onclick = e => {
    const b = e.target.closest('[data-l]:not([aria-disabled="true"])');
    if (b) {
      if (b.dataset.l != language) return options.openLanguage(b.dataset.l);
      addons = DT.found.slice();
      changeSet(fullSet(addons));
    }
  };
  element("tabs").onclick = e => {
    const b = e.target.closest("[data-t]");
    if (!b) return;
    selectTab(b.dataset.t);
  };
  element("pats").innerHTML =
    `<p>${analyzerText.known.replace("{p}", `<b>${plural(new Set(model.patternCatalog.map(x => x[0])).size, analyzerText.differentPattern)}</b>`).replace("{c}", plural(model.patternCatalog.length, "criterion", "criteria"))} <span class="mid">${analyzerText.patternShareStart}${100 * DT.pj.share}${analyzerText.patternShareMiddle}${100 * DT.pj.near}${analyzerText.patternShareEnd}</span></p>` +
    [analyzerText.patternsOfClasses, analyzerText.patternsMadeOfPatterns]
      .map((title, made) => {
        const kinds = new Map();
        for (const [kind, say, composite] of model.patternCatalog)
          if (composite == made) kinds.set(kind, [...(kinds.get(kind) || []), say]);
        return `<h2>${icon}${title}<span class="mid">${plural(kinds.size, analyzerText.pattern)}</span></h2><ul>${[...kinds]
          .map(
            ([kind, says]) =>
              `<li><b>${icon}${patternName(kind)}<span class="mid">${plural(says.length, "criterion", "criteria")}</span></b>${says.map(say => `<span class="mid">${escapeHtml(say)}</span>`).join("")}</li>`,
          )
          .join("")}</ul>`;
      })
      .join("");

  // worker
  let worker = null,
    localEngine = null;
  try {
    worker = new Worker(
      URL.createObjectURL(
        new Blob(
          [engine.toString() + ";let E;onmessage=e=>{if(e.data.d)E=engine(e.data.d);else postMessage([e.data.n,E(e.data.s)])}"],
          { type: "text/javascript" },
        ),
      ),
    );
    worker.postMessage({ d: DT });
    worker.onmessage = e => {
      if (e.data[0] == jobId) finish(e.data[1]);
    };
    worker.onerror = () => {
      worker = null;
      requestAnalysis();
    };
  } catch {
    worker = null;
  }
  let slowTimer = 0;
  function requestAnalysis() {
    jobId++;
    clearTimeout(slowTimer);
    slowTimer = setTimeout(() => (element("wait").hidden = false), curve.length ? 160 : 0);
    if (worker) worker.postMessage({ n: jobId, s: criterionSet });
    else
      setTimeout(() => {
        localEngine = localEngine || engine(DT);
        finish(localEngine(criterionSet));
      }, 20);
  }
  function summary() {
    const p = Math.round(+element("z").value),
      t = [0, 0, 0, 0, 0];
    model.methods.forEach((m, i) => (t[m[4]] += model.methodWeights[i]));
    return {
      h: actionCount,
      m: model.methods.length,
      c: curve[p][0],
      v: curve[p][1],
      a: Math.round((100 * (t[0] + t[3] + t[4])) / actionCount),
      r: Math.round((100 * t[1]) / actionCount),
      p,
    };
  }
  function finish(result) {
    clearTimeout(slowTimer);
    element("wait").hidden = true;
    if (result.empty) {
      element("note").innerHTML = `<b>${analyzerText.almostNoLogicTitle}</b> ${analyzerText.almostNoLogicBody}`;
      return;
    }
    bootModel(result);
    if (waitingDesign) root.openDesign(waitingDesign);
    const s = summary(),
      b = previousSummary,
      ar = (x, y, u = "") =>
        b && x != y ? `${formatNumber(x)}${u} → <b>${formatNumber(y)}${u}</b>` : `<b>${formatNumber(y)}${u}</b>`;
    element("note").innerHTML =
      `${analyzerText.noteActions}${ar(b && b.h, s.h)}${analyzerText.noteInPatterns}${ar(b && b.a, s.a, " %")}`;
    previousSummary = s;
  }
  function changeSet(s, hit) {
    criterionSet = s;
    try {
      localStorage.setItem(chosenAt, JSON.stringify({ set: criterionSet, adds: addons }));
    } catch {}
    renderCriteria(hit);
    if (criterionSet.length) requestAnalysis();
    else {
      jobId++;
      element("note").innerHTML = `<b>${analyzerText.emptySetTitle}</b> ${analyzerText.emptySetBody}`;
    }
  }

  // start
  new MutationObserver(() => {
    readColors();
    requestDraw();
  }).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  readColors();
  renderCriteria();
  if (criterionSet.length) requestAnalysis();
  resizeObserver.observe(element("box"));
  return root;
}
