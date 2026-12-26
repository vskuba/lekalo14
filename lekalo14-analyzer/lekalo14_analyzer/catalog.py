"""The full list of criteria for all languages -> catalog.json"""
import json
import os
A='php py js go java cs rust'.split();O=lambda s:s.split()
L=[
# id, title, group, sign, languages, how PHP finds it
('if','Condition','Decisions','if, else if',A,{'node':1}),
('case','Choice of cases','Decisions','case, match, switch',A,{'node':1}),
('ternary','Ternary','Decisions','?:, if in one line',O('php py js java cs rust'),{'node':1}),
('coalesce','Default value','Decisions','??, or, Optional',O('php py js java cs rust'),{'node':1}),
('guard','Guard clause','Decisions','a condition that ends in an error',A,{'node':1,'calls':'^abortIf$|^validate$'}),
('logic','Compound condition','Decisions','&&, ||, and, or',A,{'node':1}),
('type','Type check','Decisions','instanceof, isinstance, typeof',A,{'node':1,'functions':'^(is_[a-z]+|get_class|gettype)$'}),
('safe','Safe call','Decisions','?-> or ?.',O('php js cs rust'),{'node':1}),
('loop','Loop','Repetition','foreach, for, while',A,{'node':1}),
('collect','List processing','Repetition','array_map, map, filter, stream',A,{'functions':'^array_(map|filter|reduce|walk|column|merge|unique|intersect\\w*|diff\\w*)$'}),
('sort','Sorting','Repetition','sort, usort, sorted',A,{'functions':'^[ukar]*sort$','calls':'^(orderBy|addOrderBy|sort)$'}),
('recursion','Recursion','Repetition','a method calls itself',A,{'node':1}),
('generator','Generator','Repetition','yield',O('php py js cs'),{'node':1}),
('comprehension','List comprehension','Repetition','[x for x in …]',O('py'),{}),
('map','Data mapping','Data','three or more named fields',A,{'node':1}),
('format','Format parsing','Data','JSON, XML',A,{'functions':'^(json_(en|de)code|simplexml_load_string|parse_str|http_build_query|serialize|unserialize)$','calls':'^(loadFromJson|deserialize|serialize)$'}),
('regex','Regular expression','Data','preg_match, re, RegExp',A,{'functions':'^preg_\\w+$'}),
('text','Text processing','Data','join, split, replace',A,{'functions':'^(sprintf|implode|explode|str_\\w+|substr|trim|ltrim|rtrim|strto\\w+|ucfirst|lcfirst|ucwords|mb_\\w+|strpos|strlen)$'}),
('cast','Type cast','Data','(int), str(), parseInt',A,{'node':1,'functions':'^(intval|floatval|strval)$'}),
('calc','Calculation','Data','sum, product, rounding',A,{'node':1,'functions':'^(round|floor|ceil|number_format|bc\\w+|array_sum|max|min)$'}),
('date','Date and time','Data','DateTime, date, strtotime',A,{'new':'DateTime','functions':'^(date|gmdate|strtotime|time|microtime|mktime)$'}),
('state','Object state','Data','$this->x = …, self.x = …',O('php py js go java cs rust'),{'node':1}),
('failure','Failure handling','Errors','catch, except',O('php py js java cs'),{'node':1}),
('throw','Raising an error','Errors','throw, raise, panic',A,{'node':1}),
('finally','Always at the end','Errors','finally, defer',O('php py js go java cs'),{'node':1}),
('log','Logging','Errors','info, warning, error',A,{'calls':'^(info|error|warning|debug|critical|notice|alert)$'}),
('errvalue','Error as a value','Errors','if err != nil, Result, ?',O('go rust'),{}),
('remote','External call','Outside world','an HTTP request is sent',A,{'calls':'^(sendRequest|request|post|executeRequest)$'}),
('store','Database access','Outside world','flush, persist, find…, save',A,{'calls':'^(flush|persist|remove|find|findBy|findOneBy\\w*|findAll|createQueryBuilder)$'}),
('sql','Query building','Outside world','where, join, select',A,{'calls':'^(select|where|andWhere|orWhere|leftJoin|innerJoin|setParameter|executeQuery|executeStatement|fetch\\w*)$'}),
('file','Work with files','Outside world','open, read, write',A,{'functions':'^(fopen|fwrite|fread|fclose|file_get_contents|file_put_contents|file_exists|is_file|unlink|mkdir|fputcsv)$'}),
('event','Message or event','Outside world','publish, dispatch, emit',A,{'calls':'^(publish|dispatch|emit)$'}),
('cache','Cache','Outside world','read from it, write to it',A,{'calls':'^(getItem|save|expiresAfter|hasItem|invalidateTags)$'}),
('config','Reading a setting','Outside world','setting, environment',A,{'functions':'^getenv$','calls':'^(getParameter|getSetting\\w*|hasSetting\\w*)$'}),
('wait','Waiting','Outside world','sleep, timer',A,{'functions':'^u?sleep$'}),
('status','Status change','Domain logic','setStatus, Status::…',A,{'constants':'OrderStatus::STATUS_','calls':'^(setStatus|createFailedStatus)$'}),
('link','URL building','Domain logic','generateUrl, createUri, redirect',A,{'calls':'^(generate\\w*Url|createUri|buildUrl|generateUrl|redirect|redirectToRoute)$'}),
('secret','Signing, encryption','Security','hash, md5, openssl…',A,{'functions':'^(hash|hash_hmac|md5|sha1|openssl_\\w+|hash_equals|base64_\\w+)$','calls':'^(encrypt|decrypt)$'}),
('random','Random value','Security','random, uuid',A,{'functions':'^(random_\\w+|uniqid|mt_rand|rand)$','calls':'^uuid4$'}),
('access','Access check','Security','isGranted, permission',A,{'calls':'^(isGranted|denyAccessUnlessGranted|isPasswordValid|supports)$'}),
('hide','Hiding data','Security','mask, hide, sanitize',A,{'calls':'^(hide|mask|sanitize)\\w*$'}),
('new','Creating an object','Code structure','new, a constructor call',O('php py js java cs'),{'new':'.'}),
('closure','Anonymous function','Code structure','fn, lambda, =>',A,{'node':1}),
('static','Static call','Code structure','Class::method()',O('php py js java cs rust'),{'node':1}),
('dynamic','Reflection','Code structure','method_exists, getattr, reflection',O('php py js go java cs'),{'node':1,'functions':'^(method_exists|class_exists|property_exists|call_user_func\\w*|is_a|is_subclass_of)$'}),
('mark','Attribute on a method','Code structure','#[…], @decorator, @Annotation',O('php py js java cs rust'),{'node':1}),
('context','Resource block','Code structure','with, using, try(…)',O('py java cs'),{}),
('async','Asynchronous call','Concurrency','async, await',O('py js cs rust'),{}),
('thread','Thread start','Concurrency','go, Thread, spawn',O('go java cs rust py'),{}),
('channel','Channel','Concurrency','chan, select',O('go rust'),{}),
('lock','Lock','Concurrency','mutex, synchronized, lock',O('go java cs rust py'),{}),
('ui','Page changes','Interface','document, querySelector',O('browser'),{}),
('click','Event handler','Interface','onClick, addEventListener',O('react browser'),{}),
('bstore','Browser storage','Interface','localStorage, cookie',O('browser'),{}),
('hook','Component state','Interface','useState, useReducer',O('react'),{}),
('effect','Effect after render','Interface','useEffect',O('react'),{}),
('view','Conditional rendering','Interface','{ok && <Block/>}',O('react'),{}),
('memo','Memoization','Interface','useMemo, useCallback',O('react'),{}),
('typed','Type refinement','Data','x is T, as T',O('ts'),{}),
('stream','Data stream','Outside world','pipe, createReadStream',O('node'),{}),
('tx','Transaction','Outside world','beginTransaction, commit, rollback',A,{'calls':'^(beginTransaction|commit|roll[bB]ack|wrapInTransaction|transactional)$'}),
('route','Route','Web','@Route, @GetMapping, app.get',O('symfony laravel django fastapi spring dotnet node'),{'node':1}),
('reply','Page response','Web','JsonResponse, render, res.json',O('symfony laravel django fastapi spring dotnet node'),{'full':'HttpFoundation\\\\.*Response$','calls':'^(render|renderView|renderForm|json|redirectToRoute)$'}),
('form','Form','Web','createForm, handleRequest',O('symfony django'),{'calls':'^(createForm|createFormBuilder|handleRequest)$'}),
('rule','Validation rule','Web','Assert, buildViolation, pydantic',O('symfony laravel django fastapi spring dotnet'),{'full':'Validator\\\\Constraints\\\\','calls':'^(buildViolation|addViolation)$'}),
('inject','Service injection','Web','@Autowired, Depends, AddScoped',O('laravel fastapi spring dotnet'),{}),
('orm','Model query','Web','User::where, objects.filter',O('laravel django'),{}),
]
base='if case ternary coalesce guard loop map format calc remote store secret event'.split()
S=dict(php=base+['collect','regex','status','failure'],
 py=['if','ternary','coalesce','guard','loop','comprehension','collect','map','format','regex','calc','failure','context','mark','file','remote','store','secret','generator'],
 js=['if','case','ternary','coalesce','safe','collect','closure','map','format','async','failure','state'],
 go=['if','case','errvalue','finally','loop','map','format','calc','remote','store','thread','channel','lock'],
 java=['if','case','ternary','guard','loop','collect','map','format','calc','failure','throw','mark','new','remote','store','event','lock'],
 cs=['if','case','ternary','coalesce','safe','guard','loop','collect','map','format','calc','failure','async','context','mark','remote','store','event'],
 rust=['case','errvalue','if','loop','collect','map','format','calc','closure','async','thread','channel','lock','remote','store'])
ADD=dict(symfony=('php','Symfony','route reply form rule event config'),laravel=('php','Laravel','route reply rule inject orm event config'),
 django=('py','Django','route reply form rule orm'),fastapi=('py','FastAPI','route reply rule inject async'),
 node=('js','Node.js','route reply file stream config remote store event'),react=('js','React','hook effect view memo click'),browser=('js','Browser','ui click bstore event remote'),ts=('js','TypeScript','typed type'),
 spring=('java','Spring','route reply rule inject config tx'),dotnet=('cs','.NET','route reply rule inject config tx'))
L=[(a,b,c,d,sorted({ADD[x][0] for x in e},key=A.index) if e[0] in ADD else e,f,e if e[0] in ADD else []) for a,b,c,d,e,f in L]
ids={x[0] for x in L};assert all(set(v)<=ids for v in S.values())
for k,v in S.items():
    for i in v:assert k in next(x for x in L if x[0]==i)[4],(k,i)
for k,(l,t,v) in ADD.items():
    for i in v.split():
        x=next(x for x in L if x[0]==i);assert l in x[4] and (not x[6] or k in x[6]),(k,i)
for x in L:
    for k in x[6]:assert x[0] in ADD[k][2].split(),(x[0],k)
    assert x[6] or 1
PY = {'type': {'functions': '^(isinstance|issubclass)$'}, 'collect': {'functions': '^(map|filter|sorted|reversed)$'}, 'sort': {'functions': '^sorted$', 'calls': '^sort$'}, 'format': {'full': '^(?:json\\.(?:loads?|dumps?)|yaml\\.(?:safe_load|load|loads?|dumps?)|toml\\.(?:loads?|dumps?)|pickle\\.(?:loads?|dumps?)|xml\\.etree\\.ElementTree\\.(?:fromstring|parse)|base64\\.(?:b64encode|b64decode|encodebytes|decodebytes))$'}, 'regex': {'full': '^re\\.(?:compile|match|search|finditer|findall|sub|subn|fullmatch|split|escape)$'}, 'text': {'calls': '^(join|split|rsplit|replace|strip|lstrip|rstrip|startswith|endswith|format|removeprefix|removesuffix|partition|rpartition|encode|decode)$'}, 'cast': {'functions': '^(int|float|str|bool|bytes|complex|chr|ord)$'}, 'calc': {'functions': '^(round|abs|max|min|sum|pow|divmod)$'}, 'date': {'full': '^(?:datetime\\..*|time\\.(?:time|localtime|strftime|strptime|gmtime|ctime|monotonic|perf_counter|monotonic_ns|perf_counter_ns)|calendar\\..*)$'}, 'log': {'full': '^logging\\.(?:info|debug|warning|warn|error|exception|critical|log)$', 'calls': '^(info|debug|warning|warn|error|exception|critical|log)$'}, 'remote': {'calls': '^(get|post|put|delete|patch|head|options|request|urlopen|fetch|send)$'}, 'store': {'calls': '^(execute|executemany|executescript|fetchall|fetchone|fetchmany|commit|rollback|query|get|find|find_one|find_one_and_update|insert|insert_one|update|update_one|delete|delete_one|save|persist|flush|all|filter|create|add|remove|drop|first|last|count|collection|connect)$'}, 'sql': {'calls': '^(select|where|filter|order_by|annotate|aggregate|get|all|first|exclude|values|values_list|raw|join|inner_join|left_join|limit|offset)$'}, 'file': {'functions': '^open$', 'calls': '^(read_text|write_text|read_bytes|write_bytes|open|read|write|close|exists|is_file|is_dir|mkdir|unlink|rename|listdir|scandir|glob|touch|stat|chmod|iterdir|remove|makedirs|copy|move)$'}, 'event': {'calls': '^(publish|emit|dispatch|send|notify|trigger|post|signal|put|get)$'}, 'cache': {'calls': '^(get|set|delete|clear|has|put|add|expire|ttl|incr|decr|setex|getdel|setnx|exists|remove|update)$'}, 'config': {'calls': '^(get|getenv|load_dotenv|parse|read|get_config|config|has|sections|option)$'}, 'wait': {'functions': '^(sleep|wait|pause)$'}, 'status': {'constants': '^(?:\\w*Status|\\w*State)::\\w+$', 'calls': '^(set_status|setStatus|update_status|change_status)$'}, 'link': {'calls': '^(url_for|reverse|redirect|build_url|generate_url|href|link_to|get_absolute_url)$'}, 'secret': {'full': '^(?:hashlib\\.(?:sha256|sha1|md5|sha512|sha3_256|blake2_|new)|hmac\\.(?:new|digest|compare_digest)|base64\\.(?:b64encode|b64decode)|secrets\\.(?:token_hex|token_urlsafe|choice|compare_digest)|cryptography\\..*|bcrypt\\.(?:hashpw|checkpw)|uuid\\.(?:uuid4|uuid1))$', 'calls': '^(hexdigest|digest|encrypt|decrypt|sign|verify|hashpw|checkpw)$'}, 'random': {'functions': '^(random|randint|choice|shuffle|sample|uniform|randrange|getrandbits|token_hex|token_urlsafe|uuid4)$', 'full': '^(?:random\\.(?:random|randint|choice|shuffle|sample|uniform|randrange|getrandbits)|secrets\\.(?:token_hex|token_urlsafe|choice|compare_digest)|uuid\\.(?:uuid4|uuid1|uuid3|uuid5))$'}, 'access': {'calls': '^(is_granted|is_allowed|has_permission|check_permission|require_login|authenticate|authorize|permission_required|login_required)$'}, 'hide': {'calls': '^(hide|mask|sanitize|redact|obfuscate)\\w*$'}, 'new': {'new': '.'}, 'dynamic': {'functions': '^(getattr|setattr|delattr|hasattr|vars|globals|locals|eval|exec|__import__|import_module)$'}, 'thread': {'functions': '^(Thread|Process|Pool|Executor)$'}, 'lock': {'functions': '^(Lock|RLock|Semaphore|BoundedSemaphore|Condition|acquire|release)$'}, 'tx': {'calls': '^(begin|commit|rollback|savepoint|transaction|begin_transaction|close|dispose)$'}, 'reply': {'calls': '^(json_response|JsonResponse|render|Response|redirect)$', 'full': '^(?:fastapi\\.responses|django\\.http|flask\\.jsonify)\\..*$'}, 'form': {'calls': '^(create_form|Form|ModelForm|handle_request|validate_form)$', 'full': '^(?:django\\.forms|flask_wtf|wtforms)\\..*$'}, 'rule': {'calls': '^(Field|constr|validator)$', 'full': '^(?:pydantic|marshmallow|voluptuous)\\..*$'}, 'inject': {'functions': '^(Depends|inject)$'}}

entries = [dict(id=a, title=b, group=c, sign=d, langs=e, find=f, adds=g) for a, b, c, d, e, f, g in L]
for entry in entries:
    if entry['id'] in PY:
        entry['find_py'] = PY[entry['id']]
json.dump(dict(adds={k:dict(lang=l,title=t,set=v.split()) for k,(l,t,v) in ADD.items()},langs=dict(php='PHP',py='Python',js='JavaScript',go='Go',java='Java',cs='C#',rust='Rust'),sets=S,list=entries),open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'catalog.json'),'w'),ensure_ascii=False,indent=1);print(len(L))
