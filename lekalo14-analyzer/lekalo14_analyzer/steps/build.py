"""Put the analyzer into a map: build.py MAP OUT [FOLDER [DATA]] or MAP OUT DATA.

MAP is the page `lekalo14 map --html` wrote, OUT the page with the analyzer, FOLDER the repository it shows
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
q('</style>\n</head>',src('analyzer.css')+ic+'</style>\n</head>')
q('<div class="app" id="app">','<script id="logic-data" type="application/json">'+facts().replace('<','\\u003c')+'</script>\n<div class="app" id="app">')
# a map of lekalo14 1.3.10 and later keeps the place of the analyzer: its mark, its line of the menu and a note how to install it
KEPT='function viewAnalyzer() {' in t
if KEPT:
    i=t.index('/* ---------- the analyzer: a package of its own');j=t.index('/* ---------- menu, theme, picture ---------- */');t=t[:i]+t[j:]
    q('analyzerItem(item), ','item("#/analyzer", "Design Pattern Analyzer", null, "analyzer"), ')
else:
    t=t.replace("--k-overview:#0B7285;","--k-overview:#0B7285;--k-analyzer:#4650C8;").replace("--k-overview:#5FD9E8;","--k-overview:#5FD9E8;--k-analyzer:#A3ABFF;")
    q("  table: [[","  analyzer: [[\"M5 1.800a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM15.200 2.500a2.300 2.300 0 1 0 0 4.600 2.300 2.300 0 0 0 0-4.600zM11 8.500a5 5 0 1 0 0 10 5 5 0 0 0 0-10zM3.600 12a1.700 1.700 0 1 0 0 3.400 1.700 1.700 0 0 0 0-3.400z\", 1]],\n  table: [[")
    q(".kind.errors{color:var(--k-errors)}",".kind.errors{color:var(--k-errors)}.kind.analyzer{color:var(--k-analyzer)}")
    q('item("#/", "Overview", null, "overview"), ','item("#/", "Overview", null, "overview"), item("#/analyzer", "Design Pattern Analyzer", null, "analyzer"), ')
q('/* ---------- menu, theme, picture ---------- */','/* ---------- the analyzer: the logic of the code from single actions to one whole ---------- */\n'+engine_src+src('architecture.js')+src('analyzer.js')+'''let analyzed = null;
function viewAnalyzer() {
  if (!analyzed) {
    analyzed = analyzer(h("div.az"), JSON.parse($("logic-data").textContent), { icon: kind("analyzer").outerHTML, iconOf: design => kind(design ? "design" : "pattern").outerHTML, pattern: (name, design) => h("a.lnk", { href: link(design ? "design" : "pattern", name) }, kind(design ? "design" : "pattern"), name).outerHTML, yaml: (name, design) => { const one = (design ? DS : byName)[name]; return one ? source(one).outerHTML : ""; }, file: (p, name = p) => FILE.has(p) ? `<a class="lnk" href="#/files?${encodeURIComponent(p)}" title="${p}">${name}</a>` : `<span class="mid">${name}</span>` });
    analyzed.querySelector("h1").append(kind("analyzer"), "Design Pattern Analyzer");
  }
  return analyzed;
}
/* ---------- menu, theme, picture ---------- */''')
if not KEPT:
    q('const VIEW = { "": viewOverview, ','const VIEW = { "": viewOverview, analyzer: viewAnalyzer, ')
    q('validators: "Validators", helpers: "Helpers", exceptions: "Exceptions", errors: "Errors" })[kind]','analyzer: "Design Pattern Analyzer", validators: "Validators", helpers: "Helpers", exceptions: "Exceptions", errors: "Errors" })[kind]')
# the name of a known pattern carries the same mark here as in the list of the analyzer
q('title: "Search Google for this pattern" }, ','title: "Search Google for this pattern" }, kind("analyzer"), ')
# a mark of the legend stands beside its word: no name of its own
# newer pages already hide the marks of the legend from screen readers
if 'const mark = st => pip({ names: [""] }, st),' in t:
    q('const mark = st => pip({ names: [""] }, st),','const mark = st => { const m = pip({ names: [""] }, st); for (const a of ["title", "aria-label", "role"]) m.removeAttribute(a); m.querySelector("title")?.remove(); m.setAttribute("aria-hidden", "true"); return m; },')
# the theme button is a sign: a circle, half dark and half light
q('b => b.textContent = themeName())','themeFace)')
q('function theme() {','function themeFace(b) { b.title = themeName(); b.setAttribute("aria-label", themeName()); if (!b.querySelector("svg")) b.replaceChildren(s("svg", { viewBox: "0 0 20 20", "aria-hidden": "true" }, s("circle", { cx: 10, cy: 10, r: 7.6, fill: "none", stroke: "currentColor", "stroke-width": 1.8 }), s("path", { d: "M10 2.400a7.600 7.600 0 0 1 0 15.200z", fill: "currentColor" }))); return b; }\nfunction theme() {')
# one header over the menu and the page, the same on every page: the project and its folder, then the actions
q('<button class="btn" id="open"','<button class="btn" type="button" id="open"')
q('<b id="where"></b><button class="btn theme" type="button"></button></div>','<b id="where"></b><span class="repo-path" id="folder"></span><button class="btn png" type="button">Download PNG</button><button class="btn theme" type="button"></button></div>')
brand=re.search(r'\n    <div class="brand">.*?</div>(?=\n)',t)[0];q(brand,'');q('<b id="where"></b><span',brand.strip()+'<b id="where"></b><span')
i=t.index('function headBar(shot) {');j=t.index('\n}\n',i)+3;t=t[:i]+t[j:]
t=re.sub(r'headBar\((?:\(\) => box\.querySelector\("\.pane"\))?\), ?(?:\n\s*)?','',t);assert 'headBar' not in t
q('$("open").onclick =','document.querySelector(".top .png").onclick = e => png($("main").querySelector(".az #c, .pane") || $("main").firstChild, e.currentTarget);\n$("open").onclick =')
q('    const pad = 28, w = Math.ceil(node.scrollWidth)',"""    /* a page inside a page: the circles are a picture already, only the ground is missing */
    if (node.tagName === "CANVAS") {
      const c = document.createElement("canvas"), x = c.getContext("2d"); c.width = node.width; c.height = node.height;
      x.fillStyle = getComputedStyle(document.body).backgroundColor; x.fillRect(0, 0, c.width, c.height); x.drawImage(node, 0, 0);
      return savePng(c, btn);
    }
    const pad = 28, w = Math.ceil(node.scrollWidth)""".replace('a page inside a page: the circles','the circles'))
save=re.search(r'    h\("a", \{ href: c\.toDataURL.*?\.click\(\);\n    btn\.textContent = "Downloaded";\n',t)[0]
q(save,'    savePng(c, btn);\n')
q('async function png(node, btn) {','function savePng(c, btn) {\n'+save.replace('\n    ','\n  ')[2:]+'}\nasync function png(node, btn) {')

q('.head{margin-bottom:22px}','div.row .q{column-gap:26px}div.row .q>span{white-space:nowrap}.btn.theme{display:inline-grid;place-items:center;width:36px;height:34px;padding:0}.btn.theme svg{width:20px;height:20px}.head{margin-bottom:22px}')
# the folder of the repository next to its name: from the home folder when it lies there, the full path otherwise
folder=os.path.abspath(FOLDER or os.path.join(os.path.dirname(MAP),'..'));home=os.path.expanduser('~')
folder='~'+folder[len(home):] if folder.startswith(home+'/') else folder
q('kind("overview"), nm(D.project))','kind("overview"), "Overview")')
q('$("project").textContent = D.project;','$("project").textContent = '+(json.dumps(NAME) if NAME else 'D.project')+';\n$("folder").append(kind("files"), '+json.dumps(folder)+'); $("folder").title = '+json.dumps(folder)+';')
# the picture leaves out the styles of a narrow window, and only them: a block on one line ended the cut far too late
q('.replace(/@media\\(max-width[^]*?\\n\\}\\n/g, "")','.replace(/@media ?\\(max-width[^{]*\\{(?:[^{}]*\\{[^{}]*\\})*\\s*\\}/g, "")')
q('  setTimeout(() => { btn.textContent = text; btn.disabled = false; }, 1800);','  finally { setTimeout(() => { btn.textContent = text; btn.disabled = false; }, 1800); }')
# what sticks to the top of the window sticks under the header
q('.top{display:none}','.top{grid-column:1/-1;position:sticky;top:0;z-index:20;height:var(--head);display:flex;align-items:center;gap:10px;padding:0 36px 0 18px;background:var(--paper);border-bottom:1.5px solid var(--hair)}.top .brand{padding:0;margin-right:22px;min-width:0}.top .repo-path{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.top .btn{flex:none}#open,#where{display:none}')
q('.top{grid-column','.repo-path{font:15px/1.5 var(--mono);color:var(--muted)}.repo-path .kind{width:20px;height:20px;margin-right:9px;vertical-align:-4px}.top{grid-column')
q('/* frame */','/* frame */\n:root{--head:64px}')
q('.side{position:sticky;top:0;height:100vh;','.side{position:sticky;top:var(--head);height:calc(100vh - var(--head));')
q('.app{display:grid;grid-template-columns:276px minmax(0,1fr);min-height:100vh}','.app{display:grid;grid-template:auto minmax(0,1fr)/276px minmax(0,1fr);min-height:100vh}')
q('.find{padding:0 14px 10px}','.find{padding:14px 14px 10px}')
q('.beside{position:sticky;top:20px;max-height:calc(100vh - 40px)','.beside{position:sticky;top:calc(var(--head) + 20px);max-height:calc(100vh - var(--head) - 40px)')
q('div.row.heads{position:sticky;top:0','div.row.heads{position:sticky;top:var(--head)')
q('  .side .brand{display:none}\n','  :root{--head:54px}.top{padding:0 14px}.top .brand,.top .repo-path{display:none}#open{display:inline-block}#where{display:block}\n')
open(OUT,'w').write(t);print(len(t))
