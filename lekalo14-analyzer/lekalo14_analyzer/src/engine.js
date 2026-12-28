// Regroups the project for a set of criteria. Runs in a worker; the same input always gives the same answer.
function engine(DT) {
  const dimensions = DT.dim,
    raw = atob(DT.B),
    methodCount = DT.m.length,
    patternRules = DT.pj,
    methodVectors = new Float32Array(methodCount * dimensions);
  for (let i = 0; i < raw.length; i++) methodVectors[i] = ((raw.charCodeAt(i) << 24) >> 24) * DT.sb;
  // what tells the copies apart in the paths of .lekalo14, for example provider
  const copyWord = (DT.lk && DT.lk.w) || "copy";
  const areasBeside = 20,
    criterionIds = Object.fromEntries(DT.cat.map((c, i) => [c[0], i])),
    capitalize = s => s.charAt(0).toUpperCase() + s.slice(1),
    lowerFirst = s => (/^[A-Z]{2}/.test(s) ? s : s.charAt(0).toLowerCase() + s.slice(1));
  const plural = (n, a, b) => n + " " + (n == 1 ? a : b),
    titleCase = k => k.split("_").map(capitalize).join(" ");
  const largestEntries = (m, k) => [...m].sort((a, b) => b[1] - a[1]).slice(0, k),
    addTo = (m, k, v) => m.set(k, (m.get(k) || 0) + v);
  return function (set) {
    // Pick the methods that hold the chosen criteria and count the criteria in each method.
    function chooseMethods(criterionSet) {
      const chosenCriteria = new Set(criterionSet.map(s => criterionIds[s])),
        actions = [],
        methodIndex = new Map(),
        methods = [],
        methodActions = [];
      for (const action of DT.h)
        if (chosenCriteria.has(action[1])) {
          let methodPosition = methodIndex.get(action[0]);
          if (methodPosition === undefined) {
            methodPosition = methods.length;
            methodIndex.set(action[0], methodPosition);
            methods.push(action[0]);
            methodActions.push([]);
          }
          methodActions[methodPosition].push(actions.length);
          actions.push([methodPosition, action[1], action[2], action[3]]);
        }
      const methodCount = methods.length,
        actionCount = actions.length;
      if (methodCount < 2) return { empty: true };
      const criterionCounts = methods.map((_, i) => {
          const counts = new Map();
          for (const actionIndex of methodActions[i]) addTo(counts, actions[actionIndex][1], 1);
          return counts;
        }),
        methodWeights = methodActions.map(x => x.length);
      return {
        h: actions,
        m: methods,
        mh: methodActions,
        cnt: criterionCounts,
        W1: methodWeights,
        NM: methodCount,
        H: actionCount,
      };
    }

    // Build the Ward merge tree of the methods by a nearest-neighbour chain over their centres.
    // What is described in .lekalo14 joins first, group by group; the rest of the logic joins around it.
    function wardGrouping(methods, criterionCounts, methodCount) {
      const vectors = new Float32Array(methodCount * 2 * dimensions),
        sizes = new Float64Array(methodCount * 2),
        heights = new Float64Array(methodCount * 2),
        live = new Int32Array(methodCount),
        merged = [];
      let liveCount = 0;
      for (let i = 0; i < methodCount; i++) {
        sizes[i] = 1;
        let sumSquares = 0;
        for (const v of criterionCounts[i].values()) sumSquares += v * v;
        sumSquares = Math.sqrt(sumSquares);
        const offset = i * dimensions,
          vectorOffset = methods[i] * dimensions;
        for (let d = 0; d < dimensions; d++) vectors[offset + d] = methodVectors[vectorOffset + d];
        for (const [k, v] of criterionCounts[i]) {
          const p = DT.P[k];
          for (let d = 0; d < dimensions; d++) vectors[offset + d] += (p[d] * v) / sumSquares;
        }
      }
      const positions = new Int32Array(methodCount * 2).fill(-1);
      let nextNode = methodCount;
      // Join these nodes into one and return it. Parts of a described design pattern join at no cost of their own.
      function join(nodes, described, floor = 0) {
        liveCount = nodes.length;
        nodes.forEach((n, i) => {
          live[i] = n;
          positions[n] = i;
        });
        const chain = [];
        while (liveCount > 1) {
          if (!chain.length) chain.push(live[0]);
          for (;;) {
            const current = chain[chain.length - 1],
              offsetA = current * dimensions,
              sizeA = sizes[current];
            let best = Infinity,
              bestIndex = -1;
            const previous = chain.length > 1 ? chain[chain.length - 2] : -1;
            for (let candidateIndex = 0; candidateIndex < liveCount; candidateIndex++) {
              const candidate = live[candidateIndex];
              if (candidate == current) continue;
              const factor = (2 * sizeA * sizes[candidate]) / (sizeA + sizes[candidate]),
                offsetB = candidate * dimensions,
                lim = best / factor;
              let distance = 0;
              for (let d = 0; d < dimensions; d += 8) {
                for (let e = d; e < d + 8; e++) {
                  const difference = vectors[offsetA + e] - vectors[offsetB + e];
                  distance += difference * difference;
                }
                if (distance > lim) break;
              }
              distance *= factor;
              if (distance < best || (distance == best && candidate == previous)) {
                best = distance;
                bestIndex = candidate;
              }
            }
            if (previous >= 0 && bestIndex != previous) {
              const factor = (2 * sizeA * sizes[previous]) / (sizeA + sizes[previous]);
              let distance = 0;
              for (let d = 0; d < dimensions; d++) {
                const difference = vectors[offsetA + d] - vectors[previous * dimensions + d];
                distance += difference * difference;
              }
              if (distance * factor <= best) {
                bestIndex = previous;
                best = distance * factor;
              }
            }
            if (bestIndex == previous) {
              chain.length -= 2;
              const newNode = nextNode++,
                totalSize = sizeA + sizes[bestIndex];
              for (let d = 0; d < dimensions; d++)
                vectors[newNode * dimensions + d] =
                  (vectors[offsetA + d] * sizeA + vectors[bestIndex * dimensions + d] * sizes[bestIndex]) / totalSize;
              sizes[newNode] = totalSize;
              heights[newNode] = Math.max(described ? 0 : best, floor, heights[current], heights[bestIndex]);
              merged.push([current, bestIndex, heights[newNode], newNode]);
              for (const removedNode of [current, bestIndex]) {
                const position = positions[removedNode];
                liveCount--;
                const movedNode = live[liveCount];
                live[position] = movedNode;
                positions[movedNode] = position;
              }
              live[liveCount] = newNode;
              positions[newNode] = liveCount;
              liveCount++;
              break;
            }
            chain.push(bestIndex);
          }
        }
        return live[0];
      }
      const own = ownGroups(methods),
        joined = [],
        apart = [];
      const tops = own.tops.map(joinGroup),
        ownNode = new Map();
      // a described pattern needs no proof of likeness: it is whole by the time the rest stands in a few areas
      function bringForward(count) {
        const free = merged
            .slice(count)
            .map(e => e[2])
            .sort((a, b) => b - a),
          limit = free[areasBeside - 1],
          last = Math.max(0, ...tops.map(n => heights[n]));
        if (!(last > limit)) return;
        for (const e of merged.slice(0, count)) heights[e[3]] = e[2] *= limit / last;
      }
      // What a sign of the language proved to be one whole is joined before likeness is asked.
      function gather(nodes) {
        const left = new Set(nodes),
          wholes = [];
        for (const [, , , , , owners] of DT.fg || []) {
          const parts = owners.map(([m]) => methods.indexOf(m)).filter(i => left.delete(i));
          if (parts.length) wholes.push(join(parts));
        }
        return [...left, ...wholes];
      }
      function joinGroup(g) {
        const parts = own.parts[g].map(joinGroup),
          loose = gather(own.methods[g]),
          rest = own.design[g] && loose.length ? [join(loose)] : loose,
          node = join(parts.concat(rest), parts.length > 0);
        if (own.design[g] && loose.length) apart.push(rest[0]);
        joined.push([node, g]);
        return node;
      }
      // the described patterns meet the rest only when the rest is one whole, so nothing hides them on the way
      const describedMerges = merged.length,
        rest = own.free.length ? join(gather(own.free)) : -1;
      bringForward(describedMerges);
      if (tops.length) {
        const all = rest < 0 ? tops : tops.concat(rest);
        join(all, false, Math.max(...all.map(n => heights[n])));
      }
      const order = merged.map((_, i) => i).sort((a, b) => merged[a][2] - merged[b][2] || a - b),
        renamedNodes = new Int32Array(methodCount * 2);
      for (let i = 0; i < methodCount; i++) renamedNodes[i] = i;
      order.forEach((e, j) => (renamedNodes[merged[e][3]] = methodCount + j));
      const merges = order.map(e => [renamedNodes[merged[e][0]], renamedNodes[merged[e][1]]]),
        nodeCount = methodCount * 2 - 1;
      // a group with one part only is that part: the outer name wins, it is written last
      for (const [node, g] of joined) ownNode.set(renamedNodes[node], g);
      ownNode.apart = new Set(apart.map(n => renamedNodes[n]));
      return { T: merges, ALL: nodeCount, own: ownNode };
    }

    // Put every method under the pattern that .lekalo14 names for its file. An empty group is left out.
    function ownGroups(methods) {
      const described = DT.lk || { g: [], c: [] },
        found = {
          free: [],
          tops: [],
          parts: described.g.map(() => []),
          methods: described.g.map(() => []),
          design: described.g.map(one => one[4] > 0),
        };
      methods.forEach((x, i) => {
        const g = described.c[DT.m[x][0]] ?? -1;
        (g < 0 ? found.free : found.methods[g]).push(i);
      });
      const alive = described.g.map((_, i) => found.methods[i].length > 0);
      described.g.forEach((_, i) => {
        for (let g = i; alive[i] && g >= 0; g = described.g[g][2]) alive[g] = true;
      });
      described.g.forEach((one, i) => alive[i] && (one[2] < 0 ? found.tops : found.parts[one[2]]).push(i));
      return found;
    }

    // Find the pattern rules and build the pattern names of groups of classes.
    function findPatterns(methods, criterionCounts) {
      const classes = DT.cls,
        contracts = DT.ct,
        classCriteria = new Map();
      methods.forEach((x, i) => {
        const c = DT.m[x][0];
        let o = classCriteria.get(c);
        if (!o) classCriteria.set(c, (o = new Map()));
        for (const [k, v] of criterionCounts[i]) addTo(o, k, v);
      });
      // State the pattern of a group of classes, or null when no criterion matches it.
      function patternOfGroup(contractIndex, classList) {
        const providers = new Set(),
          counts = new Map();
        let total = 0,
          newCount = 0;
        for (const c of classList) {
          if (classes[c][2] >= 0) providers.add(classes[c][2]);
          newCount += classes[c][4];
          for (const [k, v] of classCriteria.get(c) || []) {
            addTo(counts, k, v);
            total += v;
          }
        }
        for (const j of contracts[contractIndex][2]) {
          const rule = patternRules.single[j];
          if (rule.new_share && newCount < rule.new_share * classList.length) continue;
          if (providers.size < (rule.providers || 0)) continue;
          if (rule.logic && Object.entries(rule.logic).some(([k, v]) => (counts.get(criterionIds[k]) || 0) / (total || 1) < v))
            continue;
          return rule.kind;
        }
        return null;
      }
      const members = contracts.map(() => []);
      for (const c of classCriteria.keys()) if (!classes[c][3]) for (const a of classes[c][5]) members[a].push(c);
      const twin = {};
      contracts
        .map((_, i) => i)
        .sort((a, b) => contracts[a][1] - contracts[b][1])
        .forEach(a => {
          if (!members[a].length) return;
          const k = patternOfGroup(a, members[a]);
          if (k) twin[contracts[a][4]] = k;
        });
      // Name a group of classes by its strongest contract or by the criteria it meets.
      function base(classList) {
        const groupClasses = classList.filter(c => !classes[c][3]),
          classCount = groupClasses.length;
        if (classCount < patternRules.files) return null;
        const contractCounts = new Map();
        for (const c of groupClasses) for (const a of classes[c][5]) addTo(contractCounts, a, 1);
        let best = null;
        for (const [a, v] of contractCounts) {
          if (v < 3 || v / classCount < patternRules.near) continue;
          const k = patternOfGroup(
            a,
            groupClasses.filter(c => classes[c][5].includes(a)),
          );
          if (!k) continue;
          const q = [Math.round((v / classCount) * 10), k == "plugin" ? 1 : 0, -contracts[a][1], v, -a];
          if (!best || q.reduce((s, x, i) => s || x - best.q[i], 0) > 0) best = { q, a, k, v };
        }
        if (best && best.v / classCount >= patternRules.share)
          return [
            1,
            best.k,
            best.v + " of " + classCount + " classes keep one contract, " + contracts[best.a][0],
            best.v == classCount ? "" : classCount - best.v + " without this contract",
            [],
          ];
        for (let j = 0; j < patternRules.single.length; j++) {
          if (patternRules.single[j].contract) continue;
          const v = groupClasses.filter(c => classes[c][6].includes(j)).length;
          if (v >= patternRules.share * classCount)
            return [
              1,
              patternRules.single[j].kind,
              v + " of " + classCount + " classes meet the criterion",
              v == classCount ? "" : classCount - v + " are built otherwise",
              [],
            ];
        }
        if (best)
          return [
            2,
            best.k,
            best.v + " of " + classCount + " classes keep one contract, " + contracts[best.a][0],
            "the other " + (classCount - best.v) + " need the same contract",
            [],
          ];
        const rp = new Map();
        for (const c of groupClasses) if (classes[c][7]) addTo(rp, classes[c][7], 1);
        const q = largestEntries(rp, 1)[0];
        if (
          q &&
          q[1] >= patternRules.repeat.share * classCount &&
          new Set(groupClasses.map(c => classes[c][2])).size >= patternRules.repeat.providers
        )
          return [
            3,
            twin[q[0]] || "adapter",
            q[1] + " of " + classCount + ` classes share a name across ${copyWord}s`,
            "a common interface or abstract class",
            [],
          ];
        return null;
      }
      return { C: classes, CT: contracts, base: base };
    }

    // Build the merged groups and choose the pattern of each group.
    function buildGroups(methods, methodWeights, methodCount, merges, nodeCount, classes, base, own) {
      const members = Array(nodeCount),
        groupClasses = Array(nodeCount),
        weights = new Float64Array(nodeCount),
        coverage = new Float64Array(nodeCount),
        patterns = Array(nodeCount),
        patternBlocks = Array(nodeCount),
        commonContracts = Array(nodeCount);
      for (let i = 0; i < methodCount; i++) {
        members[i] = [i];
        groupClasses[i] = [DT.m[methods[i]][0]];
        weights[i] = methodWeights[i];
        patternBlocks[i] = own.has(i) ? [i] : [];
        coverage[i] = own.has(i) ? weights[i] : 0;
        if (own.has(i)) patterns[i] = ownPattern(i, null);
      }
      // The contracts that every class of the group keeps.
      function contractsOfAll(node) {
        const [first, ...rest] = groupClasses[node].map(c => classes[c][5]);
        return new Set(first.filter(x => rest.every(t => t.includes(x))));
      }
      // The answer for a described group: its name and place are known, the found pattern only says what it looks like.
      function ownPattern(node, found) {
        const g = own.get(node),
          one = DT.lk.g[g],
          design = one[4] > 0,
          sure = found && (found[0] == 1 || found[0] == 4) ? found : null;
        commonContracts[node] = contractsOfAll(node);
        return [design ? 4 : 1, one[3] || (sure ? sure[1] : ""), sure ? sure[2] : "", "", design ? patternBlocks[node] : [], g];
      }
      // Parts of one described design pattern that are not all together yet: they have no name of their own.
      const partOfOwn = new Set();
      for (const node of [...own.keys()].filter(n => DT.lk.g[own.get(n)][4] > 0)) {
        const stack = node < methodCount ? [] : [...merges[node - methodCount]];
        while (stack.length) {
          const v = stack.pop();
          if (own.has(v) || own.apart.has(v)) continue;
          partOfOwn.add(v);
          if (v >= methodCount) stack.push(...merges[v - methodCount]);
        }
      }
      // What the signs of the language found: most methods of the group belong to the parts, three parts or more are here.
      const placeOfMethod = new Map(methods.map((x, i) => [x, i])),
        foundGroups = (DT.fg || []).map(([kind, name, file, line, partCount, owners]) => ({
          kind,
          name,
          place: file + ":" + line,
          words: DT.pj.signs.find(s => s.kind == kind),
          // an exact sign of one class needs no other classes beside it
          least: DT.pj.signs.find(s => s.kind == kind).from || patternRules.files,
          partCount,
          partsOf: new Map(owners.filter(([m]) => placeOfMethod.has(m)).map(([m, parts]) => [placeOfMethod.get(m), parts])),
        }));
      // a part without a single chosen action is not on the picture and cannot be asked for
      for (const g of foundGroups) {
        g.seenParts = new Set([...g.partsOf.values()].filter(p => p.length < g.partCount || p.length == 1).flat());
        g.seen = g.seenParts.size;
        g.partFile = new Map();
        for (const [key, parts] of g.partsOf) {
          const file = DT.files[DT.cls[DT.m[methods[key]][0]][1]];
          for (const p of parts) if (!g.partFile.has(p)) g.partFile.set(p, file);
        }
      }
      const parentGroup = new Map(),
        sizes = new Uint32Array(nodeCount).fill(1, 0, methodCount);
      merges.forEach(([x, y], j) => {
        parentGroup.set(x, methodCount + j).set(y, methodCount + j);
        sizes[methodCount + j] = sizes[x] + sizes[y];
      });
      // how many of its functions and which parts of a find every group holds
      function heldBy(g) {
        if (g.held) return g.held;
        g.held = new Map();
        for (const [i, own] of g.partsOf)
          for (let u = i; u !== undefined; u = parentGroup.get(u)) {
            if (!g.held.has(u)) g.held.set(u, { count: 0, parts: new Set() });
            const at = g.held.get(u);
            at.count++;
            if (own.length < g.partCount || own.length == 1) for (const p of own) at.parts.add(p);
          }
        return g.held;
      }
      // a bigger group is still the pattern and holds more of its parts
      function growsLater(g, node, partsHere) {
        const held = heldBy(g);
        for (let u = parentGroup.get(node); u !== undefined; u = parentGroup.get(u))
          if (held.get(u).parts.size > partsHere && held.get(u).count >= patternRules.share * sizes[u]) return true;
        return false;
      }
      function bySigns(node) {
        for (const g of foundGroups) {
          const parts = new Set();
          let count = 0;
          for (const i of members[node]) {
            const own = g.partsOf.get(i);
            if (!own) continue;
            count++;
            // what all parts share proves no choice between them
            if (own.length < g.partCount || own.length == 1) for (const p of own) parts.add(p);
          }
          // a part in the same file as the others joins the circle: do not name the pattern
          // until it is here, unless a bigger found group already claims it or it never comes:
          // where it comes the pattern may be lost among other functions
          const waiting = [...g.seenParts].some(p => {
            if (parts.has(p)) return false;
            const file = g.partFile.get(p);
            if (!file || ![...parts].some(q => g.partFile.get(q) === file)) return false;
            return !foundGroups.some(h => h !== g && h.partCount > g.partCount && [...h.partsOf.values()].some(ps => ps.includes(p)));
          });
          if (
            (!waiting || !growsLater(g, node, parts.size)) &&
            parts.size >= Math.max(g.least, patternRules.share * g.seen) &&
            count >= patternRules.share * members[node].length
          )
            return [
              1,
              g.kind,
              `${count} of ${members[node].length} functions ${g.words.found.replace("{name}", g.name)}, ${g.partCount == 1 ? "in one class" : `${parts.size} of its ${g.partCount} parts are here`}. ${g.words.place.replace("{place}", g.place)}`,
              "",
              [],
            ];
        }
        return null;
      }
      // Say whether two groups of classes use each other's contracts.
      function linked(group) {
        for (const p of group)
          for (const q of group)
            if (p != q) {
              const s = new Set(groupClasses[q]);
              for (const c of groupClasses[p])
                for (const u of classes[c][10]) if (u >= 0 ? s.has(u) : commonContracts[q].has(-1 - u)) return true;
            }
        return false;
      }
      // Choose the composite pattern of a merged group, or null when none applies.
      function compositeOf(node) {
        const blocks = patternBlocks[node];
        if (blocks.length < 2 || coverage[node] < 0.5 * weights[node]) return null;
        const patternCounts = new Map();
        for (const p of blocks) addTo(patternCounts, patterns[p][1], 1);
        let linkedOnce = null;
        const has = k => patternCounts.has(k),
          names = largestEntries(patternCounts, 6)
            .filter(([k]) => k)
            .map(([k, v]) => titleCase(k) + (v > 1 ? " ×" + v : ""))
            .join(", ");
        for (const rule of patternRules.composite) {
          if (
            !(rule.all || []).every(has) ||
            !(rule.any || []).every(g => g.some(has)) ||
            (rule.only && [...patternCounts.keys()].some(k => !rule.only.includes(k))) ||
            Object.entries(rule.count || {}).some(([k, v]) => (patternCounts.get(k) || 0) < v)
          )
            continue;
          if (rule.linked) {
            if (linkedOnce === null) linkedOnce = linked(blocks);
            if (!linkedOnce) continue;
          }
          return [4, rule.kind, "made of patterns: " + names + (rule.linked ? ". They use each other" : ""), "", blocks];
        }
        return patternCounts.size == 1
          ? [4, blocks.length ? patterns[blocks[0]][1] : "", blocks.length + " equal patterns side by side", "", blocks]
          : null;
      }
      merges.forEach(([a, b], j) => {
        const node = methodCount + j;
        members[node] = members[a].concat(members[b]);
        groupClasses[node] = [...new Set(groupClasses[a].concat(groupClasses[b]))];
        weights[node] = weights[a] + weights[b];
        let result = base(groupClasses[node]);
        // a sign of the language is an exact proof, a common parent is a weaker one
        if (foundGroups.length) result = bySigns(node) || result;
        patternBlocks[node] = patternBlocks[a].concat(patternBlocks[b]);
        coverage[node] = coverage[a] + coverage[b];
        if (partOfOwn.has(node)) return;
        if (own.has(node)) {
          patterns[node] = ownPattern(node, (result && result[0] == 1 && result) || compositeOf(node));
          patternBlocks[node] = [node];
          if (DT.lk.g[own.get(node)][4] == 0) coverage[node] = weights[node];
          return;
        }
        if (result && patternBlocks[node].some(p => patterns[p][5] !== undefined)) result = null;
        if (
          result &&
          result[0] == 1 &&
          patternBlocks[node].length > 1 &&
          coverage[node] >= 0.5 * weights[node] &&
          new Set(patternBlocks[node].map(p => patterns[p][1])).size > 1
        )
          result = null;
        if (result && result[0] == 1) {
          patternBlocks[node] = [node];
          const messageParts = result[2].split(" ");
          coverage[node] = Math.max(coverage[node], Math.round((weights[node] * messageParts[0]) / messageParts[2]));
          commonContracts[node] = contractsOfAll(node);
          patterns[node] = result;
          return;
        }
        if (result && result[0] == 3 && patternBlocks[node].length) result = null;
        result = compositeOf(node) || result;
        if (result) patterns[node] = result;
      });
      return { L: members, CL: groupClasses, WT: weights, OUT: patterns, LST: patternBlocks };
    }

    // Measure how much of every group the chosen pattern covers.
    function measureCoverage(methods, merges, methodCount, nodeCount, members, patterns, patternBlocks, weights, classes, own) {
      const coverage = new Float64Array(nodeCount),
        coverageColors = methods.map(x => (classes[DT.m[x][0]][7] ? 1 : 2));
      for (const n of [nodeCount - 1, ...own.apart].flatMap(n => patternBlocks[n]))
        if (!own.has(n)) for (const q of members[n]) coverageColors[q] = 0;
      // 3: a described design pattern holds it, 4: only a pattern of files does
      const inDesign = g => g >= 0 && (DT.lk.g[g][4] > 0 || inDesign(DT.lk.g[g][2]));
      // the file of the method decides: a group with one part only bears the name of the design pattern around it
      const inFound = new Set((DT.fg || []).flatMap(find => find[5].map(([m]) => methods.indexOf(m))));
      for (const i of inFound) if (i >= 0) coverageColors[i] = 0;
      if (DT.lk) {
        // a found design pattern goes before a pattern of files, even when it lies inside one
        patterns.forEach((p, n) => {
          const design = p && p[5] !== undefined && DT.lk.g[p[5]][4] > 0;
          if (p && p[0] == 1 && p[1] && !design) for (const i of members[n]) inFound.add(i);
        });
        methods.forEach((x, i) => {
          const g = DT.lk.c[DT.m[x][0]];
          if (g >= 0 && DT.lk.g[g][4] == 0) coverageColors[i] = inDesign(g) ? 3 : inFound.has(i) ? 0 : 4;
        });
      }
      for (let i = 0; i < methodCount; i++) coverage[i] = [0, 3, 4].includes(coverageColors[i]) ? weights[i] : 0;
      merges.forEach(([a, b], j) => (coverage[methodCount + j] = coverage[a] + coverage[b]));
      return { COV: coverage, col: coverageColors };
    }

    // `pkg/deep/mod_a.py` is Mod A, a package bears no name of its own
    function nameOfModule(file) {
      const name = file.replace(/(\/__init__)?\.py$/, "").split("/").pop();
      if (name && name !== "__init__") return name.split("_").map(capitalize).join(" ");
    }

    // `whiteListTab.js` is White list tab
    function nameOfFile(file) {
      const words = file.split("/").pop().replace(/\.\w+$/, "").replace(/([a-z0-9])([A-Z])/g, "$1 $2").replace(/[._-]+/g, " ");
      return capitalize(words.toLowerCase());
    }

    // Name every merged group and describe the classes inside it.
    function namesOfGroup(
      methods,
      criterionCounts,
      methodWeights,
      merges,
      methodCount,
      members,
      weights,
      groupClasses,
      classes,
      contracts,
      own,
    ) {
      const headNames = methods.map(x => {
          const c = classes[DT.m[x][0]];
          return c[8] >= 0 && contracts[c[8]][3] ? contracts[c[8]][3] : c[9];
        }),
        criterionNames = DT.cat.map(c => c[1]);
      // a group with at least 70 % of its actions in one file bears the name of that file
      const nameOfMainFile = (groupMembers, totalWeight) => {
        const byFile = new Map();
        for (const i of groupMembers) addTo(byFile, DT.files[classes[DT.m[methods[i]][0]][1]], methodWeights[i]);
        const [file, held] = largestEntries(byFile, 1)[0];
        if (held >= 0.7 * totalWeight) return DT.own == "py" ? nameOfModule(file) : nameOfFile(file);
      };
      // a PHP file is a class; elsewhere a piece may be a module
      const pieces = (node, count) => {
        const kinds = groupClasses[node].map(c => classes[c][11]),
          modules = DT.own == "php" ? 0 : kinds.filter(kind => kind == "module").length;
        return modules && modules >= kinds.filter(kind => kind == "class").length ? plural(count, "module", "modules") : plural(count, "class", "classes");
      };
      return merges.map((_, j) => {
        const node = methodCount + j,
          groupMembers = members[node],
          totalWeight = weights[node],
          methodNames = new Map(),
          headCounts = new Map(),
          objects = new Map(),
          criteriaCounts = new Map(),
          providers = new Set();
        let withoutProvider = 0;
        for (const methodIndex of groupMembers) {
          const methodInfo = DT.m[methods[methodIndex]],
            methodWeight = methodWeights[methodIndex];
          addTo(methodNames, methodInfo[2], methodWeight);
          addTo(headCounts, headNames[methodIndex], methodWeight);
          for (const o of methodInfo[3]) addTo(objects, o, methodWeight);
          for (const [k, z] of criterionCounts[methodIndex]) addTo(criteriaCounts, k, z);
          const providerIndex = classes[methodInfo[0]][2];
          providerIndex < 0 ? withoutProvider++ : providers.add(providerIndex);
        }
        const topMethod = largestEntries(methodNames, 1)[0],
          topHead = largestEntries(headCounts, 1)[0],
          classCount = groupClasses[node].length;
        let name = DT.own == "php" ? undefined : nameOfMainFile(groupMembers, totalWeight);
        if (name !== undefined);
        else if (classCount <= 2 || (topMethod[1] >= 0.6 * totalWeight && groupMembers.length <= 25)) name = topMethod[0];
        else if (topHead[1] >= 0.55 * totalWeight) name = topHead[0];
        else if (topMethod[1] >= 0.45 * totalWeight) name = topMethod[0];
        else {
          const objectNames = largestEntries(objects, 2)
            .filter(x => x[1] >= 0.12 * totalWeight)
            .map(x => DT.ob[x[0]]);
          name = objectNames.length && groupMembers.length > 12 ? "Logic of " + objectNames.join(" and ") : topHead[0];
        }
        let topCriteria = largestEntries(criteriaCounts, 3);
        topCriteria = topCriteria.filter((x, i) => !i || x[1] >= 0.12 * totalWeight);
        const g = own.get(node);
        if (g !== undefined) name = capitalize(DT.lk.g[g][0].replace(/_/g, " "));
        const where =
            "in " +
            pieces(node, classCount) +
            (providers.size > 1
              ? " of " + plural(providers.size, copyWord, copyWord + "s")
              : DT.own == "php" && providers.size == 1 && !withoutProvider
                ? ` of the ${copyWord} ` + DT.prov[[...providers][0]]
                : ""),
          inside = largestEntries(groupMembers.length <= 60 ? methodNames : headCounts, 6)
            .map(x => x[0])
            .filter(x => x != name)
            .slice(0, 4);
        return [
          name,
          (g === undefined ? "" : DT.lk.g[g][1] + ". ") +
            topCriteria.map((x, i) => (i ? lowerFirst(criterionNames[x[0]]) : criterionNames[x[0]])).join(", ") +
            " " +
            where +
            (inside.length ? ". Inside: " + inside.map(lowerFirst).join(", ") : ""),
        ];
      });
    }

    // Join the actions inside each method into one small merge tree.
    function joinInsideMethods(methodActions, merges, actionCount, methodCount, nodeCount) {
      const edges = [],
        node = new Int32Array(nodeCount);
      let nextNode = actionCount,
        chains = methodActions.map(q => q.map(x => [1, x]));
      for (;;) {
        const candidates = [];
        chains.forEach((w, i) => {
          for (let j = 0; j + 1 < w.length; j += 2) candidates.push([w[j][0] + w[j + 1][0], i, j]);
        });
        if (!candidates.length) break;
        candidates.sort((a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2]);
        const limit = candidates[0][0] * 1.5,
          changed = new Set();
        for (const [s, i, j] of candidates) {
          if (s > limit) break;
          edges.push([chains[i][j][1], chains[i][j + 1][1]]);
          chains[i][j] = [s, nextNode++];
          chains[i][j + 1] = null;
          changed.add(i);
        }
        for (const i of changed) chains[i] = chains[i].filter(Boolean);
      }
      chains.forEach((w, i) => (node[i] = w[0][1]));
      const methodTreeEnd = nextNode;
      merges.forEach(([a, b], j) => {
        node[methodCount + j] = nextNode++;
        edges.push([node[a], node[b]]);
      });
      return { z: edges, node, mz: methodTreeEnd };
    }

    const chosen = chooseMethods(set);
    if (chosen.empty) return chosen;
    const {
      h: actions,
      m: methods,
      mh: methodActions,
      cnt: criterionCounts,
      W1: methodWeights,
      NM: methodCount,
      H: actionCount,
    } = chosen;
    const { T: merges, ALL: nodeCount, own } = wardGrouping(methods, criterionCounts, methodCount);
    const { C: classes, CT: contracts, base } = findPatterns(methods, criterionCounts);
    const {
      L: members,
      CL: groupClasses,
      WT: weights,
      OUT: patterns,
      LST: patternBlocks,
    } = buildGroups(methods, methodWeights, methodCount, merges, nodeCount, classes, base, own);
    const { COV: coverage, col: coverageColors } = measureCoverage(
      methods,
      merges,
      methodCount,
      nodeCount,
      members,
      patterns,
      patternBlocks,
      weights,
      classes,
      own,
    );
    const groupNames = namesOfGroup(
      methods,
      criterionCounts,
      methodWeights,
      merges,
      methodCount,
      members,
      weights,
      groupClasses,
      classes,
      contracts,
      own,
    );
    const { z: edges, node, mz: methodTreeEnd } = joinInsideMethods(methodActions, merges, actionCount, methodCount, nodeCount);
    const groupResults = merges.map((_, j) => {
      const patternInfo = patterns[methodCount + j];
      return patternInfo
        ? [
            patternInfo[0],
            patternInfo[1],
            patternInfo[2],
            patternInfo[3],
            patternInfo[4]
              .filter(q => q >= methodCount)
              .sort((a, b) => coverage[b] - coverage[a])
              .map(q => node[q]),
            patternInfo[5] === undefined ? null : DT.lk.g[patternInfo[5]][0],
            patternInfo[5] === undefined ? 0 : DT.lk.g[patternInfo[5]][4],
          ]
        : null;
    });
    return {
      actions,
      methods: methods.map((x, i) => {
        const methodInfo = DT.m[x],
          classInfo = classes[methodInfo[0]];
        return [
          classInfo[0],
          methodInfo[1],
          DT.files[classInfo[1]],
          classInfo[2] < 0 ? null : DT.prov[classInfo[2]],
          coverageColors[i],
          methodInfo[2],
          "",
        ];
      }),
      methodWeights,
      merges: edges,
      methodTreeEnd,
      groupNames,
      groupPatterns: groupResults,
      groupCoverage: merges.map((_, j) => coverage[methodCount + j]),
    };
  };
}
