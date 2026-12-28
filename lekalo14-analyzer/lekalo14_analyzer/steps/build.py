"""Put the analyzer into a map: build.py MAP OUT [FOLDER [DATA]] or MAP OUT DATA.

MAP is the page `lekalo14 map --html` wrote, OUT the page with the analyzer, FOLDER the repository the code belongs to
(default: the one MAP lies in), DATA the facts of the code from export.py (default: logic.json);
a project of several languages has one DATA for each, joined like a PATH, the main language first.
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
PLAIN=json.loads(re.search(r'<script id="data"[^>]*>(.*?)</script>',t,re.S)[1])
def facts(path):
    """The data of one language with what .lekalo14 describes, the command and the score."""
    data=json.loads(open(path, encoding='utf-8').read());own=own_patterns(t,data)
    if own:data['lk']=own
    if os.environ.get('COMMAND'):data['run']=os.environ['COMMAND']
    # the facts of the scanner lie beside the data; without them the page has no score
    raw=os.path.join(os.path.dirname(os.path.abspath(path)),'facts.json')
    if os.path.isfile(raw):
        used=set(data['files'])
        rows=list(json.load(open(raw)))
        assert used<={one['file'] for one in rows},'facts.json beside the data is of another project'
        data['sc']=score_facts(rows,FOLDER or os.path.join(os.path.dirname(os.path.abspath(MAP)),'..'),PLAIN,
            own_copies(t,own['w'],set(data['prov']),{one['file'] for one in rows}) if own else {})
    return data
block=lambda name,data:f'<script id="{name}" type="application/json">'+json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')+'</script>\n'
LOGIC=[facts(path) for path in DATA.split(os.pathsep)]
# the languages of the project: {id: {files}} for those with a page, {id: {missing}} for those that could not be read
LANGUAGES=json.loads(os.environ.get('LANGUAGES') or json.dumps({one['own']:{'files':len(one['files'])} for one in LOGIC}))
if NAME:
    # the name of the project instead of the folder the map was drawn in
    old=PLAIN['project']
    t=t.replace('"project":'+json.dumps(old),'"project":'+json.dumps(NAME),1).replace('<title>'+old,'<title>'+NAME)
def q(a,b):
    global t
    assert t.count(a)==1,(t.count(a),a[:80]);t=t.replace(a,b)
# a page that waits for this file asks it, in a frame, when it was written; nothing else of it is loaded then
q('<link rel="icon"','<script>if(location.search=="?stamp"){parent.postMessage({lekalo14Stamp:document.lastModified},"*");window.stop()}</script>\n<link rel="icon"')
q('</style>\n</head>',src('analyzer.css')+ic+'</style>\n</head>')
q('<div class="app" id="app">',''.join(block('logic-data'+('-'+one['own'] if n else ''),one) for n,one in enumerate(LOGIC))+block('logic-languages',LANGUAGES)+'<div class="app" id="app">')
# the map keeps the place of the analyzer in its menu and its page says how to install it; the analyzer takes both
i=t.index('/* ---------- the analyzer: a package of its own');j=t.index('/* ---------- menu, theme, picture ---------- */');t=t[:i]+t[j:]
q('analyzerItem(item), ','item("#/analyzer", "Design Pattern Analyzer", null, "analyzer"), ')
q('/* ---------- menu, theme, picture ---------- */','/* ---------- the analyzer: the logic of the code from single actions to one whole ---------- */\n'+src('engine.js')+src('architecture.js')+src('analyzer.js')+'''/* every language of the project has a page of its own; the first one is the main language */
const LANGUAGES = JSON.parse($("logic-languages").textContent), logicFacts = {}, analyzed = {}, readLanguages = Object.keys(LANGUAGES).filter(id => LANGUAGES[id].files);
const logicBlock = id => $("logic-data-" + id) || $("logic-data"), mainLanguage = "@MAIN@";
const logicData = id => logicFacts[id] ||= JSON.parse(logicBlock(id).textContent);
let language = mainLanguage;
try { const last = localStorage.getItem("lekalo14-map-language"); if (LANGUAGES[last]?.files) language = last; } catch {}
function openLanguage(id) {
  const old = viewAnalyzer();
  language = id;
  try { localStorage.setItem("lekalo14-map-language", id); } catch {}
  old.replaceWith(viewAnalyzer());
  $("lang-" + id).focus();
}
/* the language that holds most of the code of a design pattern; the one on the screen when none does */
function languageOf(name) {
  const held = id => {
    const { lk, files, cls, m } = logicData(id);
    if (!lk) return -1; // nothing of this language is described
    const own = new Set((lk.fd[lk.g.findIndex(one => one[0] === name)] || []).flatMap(([, list]) => list.map(i => lk.fs[i])));
    return m.filter(one => own.has(files[cls[one[0]][1]])).length;
  };
  return [language, ...readLanguages].reduce((best, id) => held(id) > held(best) ? id : best);
}
/* the page of the analyzer with this design pattern open: its circle, or only its files when they hold no code */
function showDetails(name) {
  language = languageOf(name);
  location.hash = "#/analyzer";
  requestAnimationFrame(() => viewAnalyzer().openDesign(name));
}
function viewAnalyzer() {
  if (!analyzed[language]) {
    analyzed[language] = analyzer(h("div.az"), logicData(language), { languages: LANGUAGES, openLanguage, icon: kind("analyzer").outerHTML, icons: { standard: kind("standard").outerHTML, design: kind("design").outerHTML }, iconOf: name => kind(iconOf(name)).outerHTML, pattern: (name, design) => h("a.lnk", { href: link(design ? "design" : "pattern", name) }, kind(iconOf(name)), name).outerHTML, yaml: (name, design) => { const one = (design ? DS : byName)[name]; return one ? source(one).outerHTML : ""; }, file: (p, name = p) => FILE.has(p) ? `<a class="lnk" href="#/files?${encodeURIComponent(p)}" title="${p}">${name}</a>` : `<span class="mid">${name}</span>` });
    analyzed[language].querySelector("h1").append(kind("analyzer"), "Design Pattern Analyzer");
  }
  return analyzed[language];
}
/* ---------- menu, theme, picture ---------- */'''.replace('@MAIN@',LOGIC[0]['own']))
# the third tab of a design pattern leads to its circle, before the table of the copies
q('"Project Files", now ? label(now) : null], table &&','"Project Files", now ? label(now) : null], readLanguages.some(id => logicData(id).lk) && ["details", "analyzer", "Details"], table &&')
q('id => { who.copies =','id => { if (id === "details") return showDetails(d.name); who.copies =')
open(OUT,'w').write(t);print(len(t))
