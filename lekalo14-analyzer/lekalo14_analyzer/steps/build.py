"""Put the analyzer into a map: build.py MAP OUT [FOLDER [DATA]] or MAP OUT DATA.

MAP is the page `lekalo14 map --html` wrote, OUT the page with the analyzer, FOLDER the repository the code belongs to
(default: the one MAP lies in), DATA the facts of the code from export.py (default: logic.json).
A third argument ending in .json is taken as DATA. An optional NAME (the fourth argument after
FOLDER and DATA, or the fourth argument after MAP OUT DATA) sets the page title instead of
the folder name the map was written for.
The sources of the page are src/engine.js, src/analyzer.js, src/analyzer.css and the logos in ico/.
"""
import base64
import json
import os
import re
import sys

from .own import own_copies, own_patterns
from .score import score_facts

MAP,OUT=sys.argv[1:3]
FOLDER=''
DATA='logic.json'
NAME=''
if len(sys.argv)>3 and sys.argv[3].endswith('.json') and not os.path.isdir(sys.argv[3]):
    DATA=sys.argv[3]
    if len(sys.argv)>4:
        NAME=sys.argv[4]
elif len(sys.argv)>4:
    FOLDER=sys.argv[3]
    DATA=sys.argv[4]
    if len(sys.argv)>5:
        NAME=sys.argv[5]
elif len(sys.argv)>3:
    FOLDER=sys.argv[3]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src=lambda name:open(os.path.join(ROOT,'src',name)).read()
b64=lambda s:base64.b64encode(s).decode()
ic=''.join(f".az .g-{l}{{background-image:url(data:image/svg+xml;base64,{b64(open(os.path.join(ROOT, 'ico', f'{l}.svg'), 'rb').read())})}}\n" for l in 'php py js go java cs rust symfony laravel django fastapi node react ts spring dotnet'.split())
sv=lambda b:"url(data:image/svg+xml;base64,"+b64(("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16' fill='none' stroke='#59626e' stroke-width='1.4'>"+b+"</svg>").encode())+")"
ic+=".az .g-browser{background-image:"+sv("<rect x='1.4' y='2.4' width='13.2' height='11.2' rx='1.6'/><path d='M1.4 6h13.2M3.6 4.2h.1M5.6 4.2h.1'/>")+"}\n.az .g-web{background-image:"+sv("<path d='M8 1.6 14 4.8 8 8 2 4.8zM2 8l6 3.2L14 8M2 11.2l6 3.2 6-3.2'/>")+"}\n.az .g-all{background-image:"+sv("<circle cx='8' cy='8' r='6.6'/><ellipse cx='8' cy='8' rx='2.9' ry='6.6'/><path d='M1.4 8h13.2'/>")+"}\n:root[data-theme=dark] .az :is(.g-rust,.g-symfony,.g-django,.g-all,.g-web,.g-browser){filter:invert(1)}\n"
t=open(MAP).read()
def facts():
    data=json.loads(open(DATA).read());own=own_patterns(t,data)
    if own:data['lk']=own
    if os.environ.get('COMMAND'):data['run']=os.environ['COMMAND']
    # the facts of the scanner lie beside the data; without them the page has no score
    raw=os.path.join(os.path.dirname(os.path.abspath(DATA)),'facts.json')
    if os.path.isfile(raw):
        used=set(data['files'])
        rows=list(json.load(open(raw)))
        assert used<={one['file'] for one in rows},'facts.json beside the data is of another project'
        page=json.loads(re.search(r'<script id="data"[^>]*>(.*?)</script>',t,re.S)[1])
        data['sc']=score_facts(rows,FOLDER or os.path.join(os.path.dirname(os.path.abspath(MAP)),'..'),page,
            own_copies(t,own['w'],set(data['prov']),{one['file'] for one in rows}) if own else {})
    return json.dumps(data,ensure_ascii=False,separators=(',',':'))
try:
    own=json.load(open(DATA, encoding='utf-8')).get('own')
except Exception:
    own=''
engine_src=src('engine.js')
if own!='php':
    # Python: say modules when the pieces are modules, and no provider when
    # there is only one group. The page sources stay as they are.
    engine_src=engine_src.replace('plural(classCount, "class", "classes")',
        '(function(){const kinds=new Map();for(const c of groupClasses[node])kinds.set(classes[c][11],(kinds.get(classes[c][11])||0)+1);return kinds.get("module")>=(kinds.get("class")||0)?plural(classCount,"module","modules"):plural(classCount,"class","classes");})()')
    engine_src=engine_src.replace('providers.size == 1 && !withoutProvider', 'false')
    # Python: when at least 70 % of a group's actions lie in one module, the
    # group is named after that module, without the package's own name.
    pre=('        let name;\n'
         '        {\n'
         '          const fw = new Map();\n'
         '          for (const methodIndex of groupMembers) { const f = DT.files[classes[DT.m[methods[methodIndex]][0]][1]]; addTo(fw, f, methodWeights[methodIndex]); }\n'
         '          const f1 = largestEntries(fw, 1)[0];\n'
         '          if (f1 && f1[1] >= 0.7 * totalWeight) {\n'
         '            const rel = f1[0].replace(/(\\/__init__)?\\.py$/, \'\').split(\'/\').pop();\n'
         '            if (rel && rel !== \'__init__\') name = rel.split(\'/\').map(s => s.split(\'_\').map(w => w.charAt(0).toUpperCase() + w.slice(1)).join(\' \')).join(\' \');\n'
         '          }\n'
         '        }\n'
         '        if (name === undefined && classCount <= 2 || name === undefined && (topMethod[1] >= 0.6 * totalWeight && groupMembers.length <= 25)) name = topMethod[0];')
    if own not in ('php','py'):
        # JavaScript: the name of the file alone, `whiteListTab.js` is White list tab
        i=pre.index('            const rel');j=pre.index('          }\n        }\n',i)
        pre=pre[:i]+('            const rel = f1[0].split(\'/\').pop().replace(/\\.\\w+$/, \'\').replace(/([a-z0-9])([A-Z])/g, \'$1 $2\').replace(/[._-]+/g, \' \').toLowerCase();\n'
                     '            name = rel.charAt(0).toUpperCase() + rel.slice(1);\n')+pre[j:]
    assert '        let name;\n        if (classCount <= 2 || (topMethod[1] >= 0.6 * totalWeight && groupMembers.length <= 25)) name = topMethod[0];' in engine_src
    engine_src=engine_src.replace('        let name;\n        if (classCount <= 2 || (topMethod[1] >= 0.6 * totalWeight && groupMembers.length <= 25)) name = topMethod[0];', pre)
    engine_src=engine_src.replace('        else if (topHead[1] >= 0.55 * totalWeight) name = topHead[0];', '        else if (name === undefined && topHead[1] >= 0.55 * totalWeight) name = topHead[0];')
    engine_src=engine_src.replace('        else if (topMethod[1] >= 0.45 * totalWeight) name = topMethod[0];\n        else {', '        else if (name === undefined && topMethod[1] >= 0.45 * totalWeight) name = topMethod[0];\n        else if (name === undefined) {')
if NAME:
    # the name of the project instead of the folder the map was drawn in
    old=json.loads(re.search(r'<script id="data"[^>]*>(.*?)</script>',t,re.S)[1])['project']
    t=t.replace('"project":'+json.dumps(old),'"project":'+json.dumps(NAME),1).replace('<title>'+old,'<title>'+NAME)
def q(a,b):
    global t
    assert t.count(a)==1,(t.count(a),a[:80]);t=t.replace(a,b)
# a page that waits for this file asks it, in a frame, when it was written; nothing else of it is loaded then
q('<link rel="icon"','<script>if(location.search=="?stamp"){parent.postMessage({lekalo14Stamp:document.lastModified},"*");window.stop()}</script>\n<link rel="icon"')
q('</style>\n</head>',src('analyzer.css')+ic+'</style>\n</head>')
q('<div class="app" id="app">','<script id="logic-data" type="application/json">'+facts().replace('<','\\u003c')+'</script>\n<div class="app" id="app">')
# the map keeps the place of the analyzer in its menu and its page says how to install it; the analyzer takes both
i=t.index('/* ---------- the analyzer: a package of its own');j=t.index('/* ---------- menu, theme, picture ---------- */');t=t[:i]+t[j:]
q('analyzerItem(item), ','item("#/analyzer", "Design Pattern Analyzer", null, "analyzer"), ')
q('/* ---------- menu, theme, picture ---------- */','/* ---------- the analyzer: the logic of the code from single actions to one whole ---------- */\n'+engine_src+src('architecture.js')+src('analyzer.js')+'''let analyzed = null, logicFacts = null;
const logicData = () => logicFacts ||= JSON.parse($("logic-data").textContent);
/* whether a design pattern has logic to show: pictures and tables of words have none */
function hasLogic(name) {
  const { lk, m, cls, files } = logicData();
  if (!lk) return false;
  const known = new Set(m.map(one => files[cls[one[0]][1]]));
  return (lk.fd[lk.g.findIndex(one => one[0] === name)] || []).some(([, list]) => list.some(i => known.has(lk.fs[i])));
}
/* the page of the analyzer with the circle of this design pattern open */
function showDetails(name) {
  location.hash = "#/analyzer";
  requestAnimationFrame(() => viewAnalyzer().openDesign(name));
}
function viewAnalyzer() {
  if (!analyzed) {
    analyzed = analyzer(h("div.az"), logicData(), { icon: kind("analyzer").outerHTML, iconOf: design => kind(design ? "design" : "pattern").outerHTML, pattern: (name, design) => h("a.lnk", { href: link(design ? "design" : "pattern", name) }, kind(design ? "design" : "pattern"), name).outerHTML, yaml: (name, design) => { const one = (design ? DS : byName)[name]; return one ? source(one).outerHTML : ""; }, file: (p, name = p) => FILE.has(p) ? `<a class="lnk" href="#/files?${encodeURIComponent(p)}" title="${p}">${name}</a>` : `<span class="mid">${name}</span>` });
    analyzed.querySelector("h1").append(kind("analyzer"), "Design Pattern Analyzer");
  }
  return analyzed;
}
/* ---------- menu, theme, picture ---------- */''')
# the third tab of a design pattern leads to its circle
q('"Project Files", now ? label(now) : null]].filter(Boolean)','"Project Files", now ? label(now) : null], hasLogic(d.name) && ["details", "analyzer", "Details"]].filter(Boolean)')
q('id => { if (id === "copies") inTree','id => { if (id === "details") return showDetails(d.name); if (id === "copies") inTree')
# the name of a known pattern carries the same mark here as in the list of the analyzer
q('title: "Search Google for this pattern" }, ','title: "Search Google for this pattern" }, kind("analyzer"), ')
open(OUT,'w').write(t);print(len(t))
