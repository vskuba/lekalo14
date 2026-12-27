// Mechanical facts of a Go project: types, functions, links. Reads only, standard library only.
//
//	go run scan_go.go ROOT OUT DIR [DIR ...]
//
// The methods of one type may stand in many files, so a type has one record for every file with its methods.
// Whether a type keeps an interface of the project is read from the methods and their signatures, as the compiler does.
package main

import (
	"encoding/json"
	"fmt"
	"go/ast"
	"go/parser"
	"go/printer"
	"go/token"
	"os"
	"path"
	"path/filepath"
	"regexp"
	"sort"
	"strconv"
	"strings"
)

type record struct {
	Name    string                    `json:"name"`
	Kind    string                    `json:"kind"`
	File    string                    `json:"file"`
	Unit    string                    `json:"unit"`
	Ext     []string                  `json:"ext"`
	Impl    []string                  `json:"impl"`
	Lines   int                       `json:"lines"`
	Dec     int                       `json:"dec"`
	Uses    map[string]int            `json:"uses"`
	Ctor    []string                  `json:"ctor"`
	New     []string                  `json:"new"`
	Methods map[string]int            `json:"methods"`
	Crit    map[string]map[string]int `json:"crit"`
	Span    map[string][2]int         `json:"span"`
	Params  map[string]int            `json:"params"`
	Hits    map[string][][2]any       `json:"hits"`
}

type source struct {
	rel, dir, module string
	tree             *ast.File
	imports          map[string]string // the name in the file -> the path
}

type typeInfo struct {
	name    string // the record of the file that declares it
	spec    *ast.TypeSpec
	from    *source
	methods map[string]string // name -> signature
	embeds  []string          // names of types inside, `pkg.T` or `T`
}

type scanner struct {
	root    string
	fset    *token.FileSet
	module  string
	sources []*source
	types   map[string]*typeInfo // dir + "\x00" + name
	funcs   map[string]string    // dir + "\x00" + name -> module record
	records map[string]*record
	order   []string
}

var generated = regexp.MustCompile(`(?m)^// Code generated .* DO NOT EDIT\.$`)
var skipped = map[string]bool{"vendor": true, "node_modules": true, "testdata": true}

func newRecord(name, kind string, from *source) *record {
	return &record{Name: name, Kind: kind, File: from.rel, Unit: from.dir, Ext: []string{}, Impl: []string{}, Uses: map[string]int{}, Ctor: []string{}, New: []string{},
		Methods: map[string]int{}, Crit: map[string]map[string]int{}, Span: map[string][2]int{}, Params: map[string]int{}, Hits: map[string][][2]any{}}
}

func (s *scanner) record(name, kind string, from *source) *record {
	if r := s.records[name]; r != nil {
		return r
	}
	r := newRecord(name, kind, from)
	s.records[name] = r
	s.order = append(s.order, name)
	return r
}

func (s *scanner) line(p token.Pos) int { return s.fset.Position(p).Line }

func importName(p string) string {
	base := path.Base(p)
	if regexp.MustCompile(`^v\d+$`).MatchString(base) {
		base = path.Base(path.Dir(p))
	}
	base = strings.TrimPrefix(strings.TrimSuffix(base, ".go"), "go.")
	base = regexp.MustCompile(`\.v\d+$`).ReplaceAllString(base, "")
	return strings.TrimPrefix(base, "go-")
}

// localDir answers the folder of a package of this project, and whether it is one.
func (s *scanner) localDir(importPath string) (string, bool) {
	if s.module == "" || (importPath != s.module && !strings.HasPrefix(importPath, s.module+"/")) {
		return "", false
	}
	return strings.TrimPrefix(strings.TrimPrefix(importPath, s.module), "/"), true
}

func dotted(rel string) string {
	return strings.ReplaceAll(strings.ReplaceAll(strings.TrimSuffix(rel, ".go"), ".", "_"), "/", ".")
}

func (s *scanner) read(dirs []string) (files int, bad []string) {
	seen := map[string]bool{}
	for _, one := range dirs {
		_ = filepath.WalkDir(filepath.Join(s.root, one), func(full string, d os.DirEntry, err error) error {
			if err != nil {
				return err
			}
			name := d.Name()
			if d.IsDir() {
				if full != s.root && (skipped[name] || strings.HasPrefix(name, ".") || strings.HasPrefix(name, "_")) {
					return filepath.SkipDir
				}
				return nil
			}
			rel, _ := filepath.Rel(s.root, full)
			rel = filepath.ToSlash(rel)
			if !strings.HasSuffix(name, ".go") || strings.HasSuffix(name, "_test.go") || seen[rel] {
				return nil
			}
			seen[rel] = true
			text, err := os.ReadFile(full)
			if err != nil {
				return err
			}
			if generated.Match(text) {
				return nil
			}
			files++
			tree, err := parser.ParseFile(s.fset, rel, text, parser.SkipObjectResolution)
			if err != nil {
				bad = append(bad, rel+": "+err.Error())
				return nil
			}
			dir := path.Dir(rel)
			if dir == "." {
				dir = ""
			}
			one := &source{rel: rel, dir: dir, module: dotted(rel), tree: tree, imports: map[string]string{}}
			for _, i := range tree.Imports {
				p, _ := strconv.Unquote(i.Path.Value)
				if i.Name != nil {
					one.imports[i.Name.Name] = p
				} else {
					one.imports[importName(p)] = p
				}
			}
			s.sources = append(s.sources, one)
			return nil
		})
	}
	return files, bad
}

// signature writes the types of a function with the full paths of their packages and without the names of the values.
func (s *scanner) signature(f *ast.FuncType, from *source) string {
	list := func(l *ast.FieldList) string {
		var out []string
		if l != nil {
			for _, one := range l.List {
				for i := 0; i < max(1, len(one.Names)); i++ {
					out = append(out, s.typeText(one.Type, from))
				}
			}
		}
		return "(" + strings.Join(out, ",") + ")"
	}
	return list(f.Params) + list(f.Results)
}

func (s *scanner) typeText(e ast.Expr, from *source) string {
	switch t := e.(type) {
	case *ast.Ident:
		if s.types[from.dir+"\x00"+t.Name] != nil {
			return from.dir + "/" + t.Name
		}
		if t.Name == "any" {
			return "interface{}"
		}
		return t.Name
	case *ast.SelectorExpr:
		if x, ok := t.X.(*ast.Ident); ok {
			if p, ok := from.imports[x.Name]; ok {
				if dir, local := s.localDir(p); local {
					return dir + "/" + t.Sel.Name
				}
				return p + "/" + t.Sel.Name
			}
		}
	case *ast.StarExpr:
		return "*" + s.typeText(t.X, from)
	case *ast.ArrayType:
		if t.Len == nil {
			return "[]" + s.typeText(t.Elt, from)
		}
	case *ast.Ellipsis:
		return "..." + s.typeText(t.Elt, from)
	case *ast.MapType:
		return "map[" + s.typeText(t.Key, from) + "]" + s.typeText(t.Value, from)
	case *ast.ChanType:
		return fmt.Sprintf("chan%d %s", t.Dir, s.typeText(t.Value, from))
	case *ast.FuncType:
		return "func" + s.signature(t, from)
	}
	var b strings.Builder
	_ = printer.Fprint(&b, s.fset, e)
	return b.String()
}

func baseName(e ast.Expr) string {
	switch t := e.(type) {
	case *ast.StarExpr:
		return baseName(t.X)
	case *ast.ParenExpr:
		return baseName(t.X)
	case *ast.IndexExpr:
		return baseName(t.X)
	case *ast.IndexListExpr:
		return baseName(t.X)
	case *ast.Ident:
		return t.Name
	case *ast.SelectorExpr:
		if x, ok := t.X.(*ast.Ident); ok {
			return x.Name + "." + t.Sel.Name
		}
	}
	return ""
}

func (s *scanner) typeOf(name string, from *source) *typeInfo {
	if pkg, one, ok := strings.Cut(name, "."); ok {
		if dir, local := s.localDir(from.imports[pkg]); local {
			return s.types[dir+"\x00"+one]
		}
		return nil
	}
	return s.types[from.dir+"\x00"+name]
}

func (s *scanner) declare() {
	for _, from := range s.sources {
		for _, d := range from.tree.Decls {
			g, ok := d.(*ast.GenDecl)
			if !ok || g.Tok != token.TYPE {
				continue
			}
			for _, one := range g.Specs {
				t := one.(*ast.TypeSpec)
				s.types[from.dir+"\x00"+t.Name.Name] = &typeInfo{name: from.module + "." + t.Name.Name, spec: t, from: from, methods: map[string]string{}}
			}
		}
	}
	for _, from := range s.sources {
		for _, d := range from.tree.Decls {
			f, ok := d.(*ast.FuncDecl)
			if !ok {
				continue
			}
			if f.Recv == nil {
				s.funcs[from.dir+"\x00"+f.Name.Name] = from.module
			} else if t := s.types[from.dir+"\x00"+baseName(f.Recv.List[0].Type)]; t != nil {
				t.methods[f.Name.Name] = s.signature(f.Type, from)
			}
		}
	}
	for _, t := range s.types {
		switch e := t.spec.Type.(type) {
		case *ast.StructType:
			for _, f := range e.Fields.List {
				if len(f.Names) == 0 {
					t.embeds = append(t.embeds, baseName(f.Type))
				}
			}
		case *ast.InterfaceType:
			for _, f := range e.Methods.List {
				if m, ok := f.Type.(*ast.FuncType); ok {
					for _, n := range f.Names {
						t.methods[n.Name] = s.signature(m, t.from)
					}
				} else if n := baseName(f.Type); n != "" {
					t.embeds = append(t.embeds, n)
				}
			}
		}
	}
}

// allMethods holds the methods of the types inside too; whole is false when one of them is from another project.
func (s *scanner) allMethods(t *typeInfo, seen map[*typeInfo]bool) (all map[string]string, whole bool) {
	all, whole = map[string]string{}, true
	if seen[t] {
		return
	}
	seen[t] = true
	for _, e := range t.embeds {
		inner := s.typeOf(e, t.from)
		if inner == nil {
			whole = false
			continue
		}
		got, ok := s.allMethods(inner, seen)
		whole = whole && ok
		for n, sig := range got {
			all[n] = sig
		}
	}
	for n, sig := range t.methods {
		all[n] = sig
	}
	return
}

func isInterface(t *typeInfo) bool { _, ok := t.spec.Type.(*ast.InterfaceType); return ok }

func (s *scanner) contracts() {
	var keys []string
	for k := range s.types {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	for _, k := range keys {
		t := s.types[k]
		r := s.records[t.name]
		if r == nil {
			continue
		}
		for _, e := range t.embeds {
			if inner := s.typeOf(e, t.from); inner != nil {
				// a struct inside a struct is a part, not a parent: it cannot call back what the outer one redefines
				if isInterface(inner) && isInterface(t) {
					r.Ext = append(r.Ext, inner.name)
				} else if isInterface(inner) {
					r.Impl = append(r.Impl, inner.name)
				} else {
					r.Uses[inner.name]++
				}
			}
		}
		if isInterface(t) {
			continue
		}
		mine, _ := s.allMethods(t, map[*typeInfo]bool{})
		for _, k2 := range keys {
			i := s.types[k2]
			if !isInterface(i) {
				continue
			}
			wanted, whole := s.allMethods(i, map[*typeInfo]bool{})
			// an interface with a part we cannot see, or without methods, proves nothing
			keeps := whole && len(wanted) > 0
			for n, sig := range wanted {
				keeps = keeps && mine[n] == sig
			}
			if keeps && !has(r.Impl, i.name) {
				r.Impl = append(r.Impl, i.name)
			}
		}
	}
}

func has(all []string, one string) bool {
	for _, x := range all {
		if x == one {
			return true
		}
	}
	return false
}

type rule struct {
	id string
	re *regexp.Regexp
}

func rules(rows ...string) (out []rule) {
	for i := 0; i < len(rows); i += 2 {
		out = append(out, rule{rows[i], regexp.MustCompile(rows[i+1])})
	}
	return
}

// path of the package + "." + name of the function
var packageCalls = rules(
	"format", `^encoding/(json|xml|csv|gob)\.\w+$|yaml(\.v\d)?\.\w+$`,
	"text", `^strings\.\w+$|^fmt\.(Sprint\w*|Fprint\w*|Append\w*)$|^bytes\.(Join|Split\w*|Replace\w*|Trim\w*)$`,
	"cast", `^strconv\.\w+$`,
	"regex", `^regexp\.\w+$`,
	"calc", `^math\.\w+$|^math/big\.\w+$`,
	"date", `^time\.(Now|Parse\w*|Since|Until|Unix\w*|Date)$`,
	"wait", `^time\.(Sleep|After|AfterFunc|Tick|NewTimer|NewTicker)$`,
	"sort", `^sort\.\w+$|^slices\.Sort\w*$`,
	"collect", `^(slices|maps)\.(Collect|Values|Keys|Index\w*|Contains\w*|Delete\w*|Compact\w*)$|samber/lo\.\w+$`,
	"log", `^log(/slog)?\.\w+$|(logrus|zap|zerolog|/log)\.\w+$|^fmt\.Print\w*$`,
	"remote", `^net/http\.(Get|Post|PostForm|Head|NewRequest\w*)$|^net\.Dial\w*$`,
	"file", `^os\.(Open\w*|Create\w*|ReadFile|WriteFile|ReadDir|Remove\w*|Mkdir\w*|Rename|Stat)$|^io/ioutil\.(ReadFile|WriteFile|ReadDir|Temp\w*)$`,
	"config", `^os\.(Getenv|LookupEnv|Setenv|Environ)$|godotenv\.\w+$|viper\.\w+$|^flag\.\w+$`,
	"link", `^net/url\.\w+$|^net/http\.Redirect$|go-querystring/query\.\w+$`,
	"secret", `^crypto/(hmac|md5|sha\d+|aes|cipher|rsa|ecdsa|ed25519|subtle|x509)\.\w+$|^encoding/(base64|hex)\.\w+$|bcrypt\.\w+$|jwt(-go)?(/v\d)?\.\w+$`,
	"random", `^math/rand(/v2)?\.\w+$|^crypto/rand\.\w+$|uuid\.(New\w*|Must)$`,
	"dynamic", `^reflect\.\w+$`,
	"sql", `^database/sql\.\w+$|squirrel\.\w+$`,
	"cache", `cache\.\w+$`,
)

// name of the thing before the dot + "." + name of the method
var methodCalls = rules(
	"remote", `(?i:client|http|rpc)\w*\.(Do|Get|Post|Put|Delete|Patch|Call|Send|Request)\w*$`,
	"store", `(?i:redis|db|database|storage|bucket|store|repo\w*)\.(Get|Set|Del|Find|Save|Insert|Update|Delete|Create|First|Scan|Exists|Expire|Object)\w*$`,
	"sql", `(?i:db|tx|stmt|rows)\.(Query|Exec|Prepare|Scan|Where|Select|Join)\w*$`,
	"cache", `(?i:cache)\.(Get|Set|Put|Del|Delete|Has|Clear|Add)\w*$`,
	"tx", `\.(Begin|BeginTx|Commit|Rollback)$`,
	"log", `(?i:log|logger)\.(Info|Error|Warn|Warning|Debug|Fatal|Panic|Print|Notice|Critical|Alert|Emergency|Log|With)\w*$`,
	"format", `(?i:encoder|decoder|NewEncoder|NewDecoder)\.(Encode|Decode)$`,
	"regex", `\.(MatchString|FindString\w*|FindAllString\w*|ReplaceAllString\w*|FindSubmatch\w*)$`,
	"date", `\.(Format|AddDate|Truncate|Unix|UnixNano|UnixMilli)$`,
	"lock", `\.(Lock|RLock|TryLock)$`,
	"event", `\.(Publish|Emit|Dispatch|Broadcast|Notify)\w*$`,
	"status", `\.(Set|Update|Change)Status$`,
)

// the name alone, of a function or a method
var anyCalls = rules(
	"access", `^(Is|Has|Check|Can|Require)\w*(Permission|Permissions|Access|Granted|Allowed|Role)\w*$|^(Authorize|Authenticate)\w*$`,
	"hide", `^(?i:mask|hide|sanitize|redact)\w*$`,
)
var basicTypes = regexp.MustCompile(`^(u?int(8|16|32|64)?|float(32|64)|string|bool|byte|rune|complex(64|128))$`)
var errorName = regexp.MustCompile(`(?i)err(s|or|ors)?\d*$`)
var arithmetic = map[token.Token]bool{token.ADD: true, token.SUB: true, token.MUL: true, token.QUO: true, token.REM: true,
	token.ADD_ASSIGN: true, token.SUB_ASSIGN: true, token.MUL_ASSIGN: true, token.QUO_ASSIGN: true, token.REM_ASSIGN: true}

func lastName(e ast.Expr) string {
	switch t := e.(type) {
	case *ast.Ident:
		return t.Name
	case *ast.SelectorExpr:
		return t.Sel.Name
	case *ast.CallExpr:
		return lastName(t.Fun)
	case *ast.ParenExpr:
		return lastName(t.X)
	case *ast.StarExpr:
		return lastName(t.X)
	case *ast.IndexExpr:
		return lastName(t.X)
	}
	return ""
}

func isNil(e ast.Expr) bool { i, ok := e.(*ast.Ident); return ok && i.Name == "nil" }

// asksForError: the condition compares an error with nil, alone or beside others.
func asksForError(e ast.Expr) bool {
	b, ok := e.(*ast.BinaryExpr)
	if !ok {
		return false
	}
	if b.Op == token.LAND || b.Op == token.LOR {
		return asksForError(b.X) || asksForError(b.Y)
	}
	return (b.Op == token.NEQ || b.Op == token.EQL) && isNil(b.Y) && errorName.MatchString(lastName(b.X))
}

// endsInError: the first thing the branch does is to stop with a new error.
func (s *scanner) endsInError(b *ast.BlockStmt) bool {
	if len(b.List) == 0 {
		return false
	}
	var made ast.Expr
	switch t := b.List[0].(type) {
	case *ast.ReturnStmt:
		if len(t.Results) > 0 {
			made = t.Results[len(t.Results)-1]
		}
	case *ast.ExprStmt:
		c, ok := t.X.(*ast.CallExpr)
		return ok && lastName(c.Fun) == "panic"
	}
	c, ok := made.(*ast.CallExpr)
	if !ok {
		return false
	}
	name := lastName(c.Fun)
	if sel, ok := c.Fun.(*ast.SelectorExpr); ok && name == "New" {
		return lastName(sel.X) == "errors"
	}
	return name == "Errorf" || (strings.HasPrefix(name, "New") && strings.HasSuffix(name, "Error"))
}

func hasText(e ast.Expr) bool {
	switch t := e.(type) {
	case *ast.BasicLit:
		return t.Kind == token.STRING
	case *ast.BinaryExpr:
		return t.Op == token.ADD && (hasText(t.X) || hasText(t.Y))
	case *ast.ParenExpr:
		return hasText(t.X)
	}
	return false
}

type body struct {
	s        *scanner
	from     *source
	r        *record
	method   string
	receiver string
	self     string
	loops    int
	local    map[string]bool
}

func (b *body) hit(id string, p token.Pos) {
	r, m := b.r, b.method
	r.Hits[m] = append(r.Hits[m], [2]any{id, b.s.line(p)})
	if r.Crit[m] == nil {
		r.Crit[m] = map[string]int{}
	}
	r.Crit[m][id]++
	r.Methods[m]++
	r.Dec++
}

func (b *body) use(name string) {
	if name != b.r.Name {
		b.r.Uses[name]++
	}
}

func (b *body) call(c *ast.CallExpr) {
	hit := func(id string, p token.Pos) { b.hit(id, p) }
	switch f := c.Fun.(type) {
	case *ast.ArrayType:
		hit("cast", c.Pos())
	case *ast.Ident:
		switch {
		case f.Name == "panic":
			hit("throw", c.Pos())
		case f.Name == "append" && b.loops > 0:
			hit("collect", c.Pos())
		case f.Name == "make" && len(c.Args) > 0:
			if _, ok := c.Args[0].(*ast.ChanType); ok {
				hit("channel", c.Pos())
			}
		case basicTypes.MatchString(f.Name) && len(c.Args) == 1:
			hit("cast", c.Pos())
		case b.receiver == "" && f.Name == b.self:
			hit("recursion", c.Pos())
		}
		b.anyCall(f.Name, c.Pos())
	case *ast.SelectorExpr:
		name, at := f.Sel.Name, f.Sel.Pos()
		b.anyCall(name, at)
		if x, ok := f.X.(*ast.Ident); ok {
			if p, known := b.from.imports[x.Name]; known && !b.local[x.Name] {
				for _, one := range packageCalls {
					if one.re.MatchString(p + "." + name) {
						hit(one.id, at)
					}
				}
				return
			}
			if b.receiver != "" && x.Name == b.receiver && name == b.self {
				hit("recursion", at)
			}
		}
		for _, one := range methodCalls {
			if one.re.MatchString(lastName(f.X) + "." + name) {
				hit(one.id, at)
			}
		}
	}
}

func (b *body) anyCall(name string, p token.Pos) {
	for _, one := range anyCalls {
		if one.re.MatchString(name) {
			b.hit(one.id, p)
		}
	}
}

func (b *body) walk(n ast.Node) {
	loops := 0
	switch t := n.(type) {
	case nil:
		return
	case *ast.IfStmt:
		switch {
		case asksForError(t.Cond):
			b.hit("errvalue", t.Pos())
		case b.s.endsInError(t.Body):
			b.hit("guard", t.Pos())
		default:
			b.hit("if", t.Pos())
		}
	case *ast.CaseClause:
		if t.List != nil {
			b.hit("case", t.Pos())
		}
	case *ast.TypeSwitchStmt:
		b.hit("type", t.Pos())
	case *ast.TypeAssertExpr:
		if t.Type != nil {
			b.hit("type", t.Pos())
		}
	case *ast.ForStmt, *ast.RangeStmt:
		b.hit("loop", n.Pos())
		loops = 1
	case *ast.BinaryExpr:
		if t.Op == token.LAND || t.Op == token.LOR {
			b.hit("logic", t.Pos())
		} else if hasText(t) {
			b.hit("text", t.Pos())
		} else if arithmetic[t.Op] {
			b.hit("calc", t.Pos())
		}
	case *ast.IncDecStmt:
		if b.loops == 0 {
			b.hit("calc", t.Pos())
		}
	case *ast.AssignStmt:
		if arithmetic[t.Tok] {
			if len(t.Rhs) == 1 && hasText(t.Rhs[0]) {
				b.hit("text", t.Pos())
			} else {
				b.hit("calc", t.Pos())
			}
		}
		for _, l := range t.Lhs {
			if sel, ok := l.(*ast.SelectorExpr); ok && b.receiver != "" {
				if x, ok := sel.X.(*ast.Ident); ok && x.Name == b.receiver {
					b.hit("state", t.Pos())
					break
				}
			}
		}
	case *ast.CompositeLit:
		named := 0
		for _, e := range t.Elts {
			if _, ok := e.(*ast.KeyValueExpr); ok {
				named++
			}
		}
		if named >= 3 {
			b.hit("map", t.Pos())
		}
		if t.Type != nil {
			if one := b.s.typeOf(baseName(t.Type), b.from); one != nil && !has(b.r.New, one.name) {
				b.r.New = append(b.r.New, one.name)
			}
		}
	case *ast.DeferStmt:
		b.hit("finally", t.Pos())
	case *ast.GoStmt:
		b.hit("thread", t.Pos())
	case *ast.SelectStmt, *ast.SendStmt:
		b.hit("channel", n.Pos())
	case *ast.UnaryExpr:
		if t.Op == token.ARROW {
			b.hit("channel", t.Pos())
		}
	case *ast.FuncLit:
		b.hit("closure", t.Pos())
	case *ast.CallExpr:
		b.call(t)
	case *ast.SelectorExpr:
		if x, ok := t.X.(*ast.Ident); ok && !b.local[x.Name] {
			if p, known := b.from.imports[x.Name]; known {
				b.useOf(p, t.Sel.Name)
				return
			}
		}
		b.walk(t.X) // the name after the dot is no name of the package
		return
	case *ast.KeyValueExpr:
		if _, field := t.Key.(*ast.Ident); field {
			b.walk(t.Value)
			return
		}
	case *ast.Ident:
		if !b.local[t.Name] {
			if one := b.s.types[b.from.dir+"\x00"+t.Name]; one != nil {
				b.use(one.name)
			} else if module, ok := b.s.funcs[b.from.dir+"\x00"+t.Name]; ok {
				b.use(module)
			}
		}
		return
	}
	b.loops += loops
	for _, c := range children(n) {
		b.walk(c)
	}
	b.loops -= loops
	// a value made here hides a package of the same name from here on: client := client.New()
	switch t := n.(type) {
	case *ast.AssignStmt:
		if t.Tok == token.DEFINE {
			for _, l := range t.Lhs {
				b.local[lastName(l)] = true
			}
		}
	case *ast.ValueSpec:
		if b.method != "top level" {
			for _, l := range t.Names {
				b.local[l.Name] = true
			}
		}
	}
}

func (b *body) useOf(importPath, name string) {
	dir, local := b.s.localDir(importPath)
	if !local {
		b.use(strings.ReplaceAll(importPath, ".", "_") + "." + name)
	} else if one := b.s.types[dir+"\x00"+name]; one != nil {
		b.use(one.name)
	} else if module, ok := b.s.funcs[dir+"\x00"+name]; ok {
		b.use(module)
	}
}

func children(n ast.Node) (out []ast.Node) {
	first := true
	ast.Inspect(n, func(c ast.Node) bool {
		if first {
			first = false
			return true
		}
		if c != nil {
			out = append(out, c)
		}
		return false
	})
	return
}

func (s *scanner) facts() {
	for _, from := range s.sources {
		home := s.record(from.module, "module", from)
		home.Lines = s.fset.File(from.tree.Pos()).LineCount()
		take := func(r *record, name string, span ast.Node, nodes []ast.Node, receiver string, f *ast.FuncType) {
			method, i := name, 2
			for _, used := r.Span[method]; used; _, used = r.Span[method] {
				method = fmt.Sprintf("%s %d", name, i)
				i++
			}
			r.Methods[method] = 0
			r.Span[method] = [2]int{s.line(span.Pos()), s.line(span.End())}
			b := &body{s: s, from: from, r: r, method: method, receiver: receiver, self: name, local: map[string]bool{}}
			if f != nil {
				r.Params[method] = f.Params.NumFields()
				for _, p := range f.Params.List {
					for _, n := range p.Names {
						b.local[n.Name] = true
					}
				}
			}
			for _, n := range nodes {
				b.walk(n)
			}
		}
		var values []ast.Node
		for _, d := range from.tree.Decls {
			switch t := d.(type) {
			case *ast.GenDecl:
				if t.Tok == token.VAR || t.Tok == token.CONST {
					values = append(values, t)
				}
				if t.Tok != token.TYPE {
					continue
				}
				for _, one := range t.Specs {
					spec := one.(*ast.TypeSpec)
					info := s.types[from.dir+"\x00"+spec.Name.Name]
					kind := "class"
					if isInterface(info) {
						kind = "interface"
					}
					r := s.record(info.name, kind, from)
					r.Kind = kind
					r.Lines += s.line(spec.End()) - s.line(spec.Pos()) + 1
					if i, ok := spec.Type.(*ast.InterfaceType); ok {
						for _, f := range i.Methods.List {
							for _, n := range f.Names {
								r.Methods[n.Name] = 0
							}
						}
					}
					// the declaration of the type itself is a method of the record, named after the type,
					// so its hits have a span to stand on
					method, i := spec.Name.Name, 2
					for {
						if _, ok := r.Span[method]; !ok {
							break
						}
						method = fmt.Sprintf("%s %d", spec.Name.Name, i)
						i++
					}
					r.Methods[method] = 0
					r.Span[method] = [2]int{s.line(spec.Pos()), s.line(spec.End())}
					(&body{s: s, from: from, r: r, method: method, self: spec.Name.Name, local: map[string]bool{}}).walk(spec.Type)
				}
			case *ast.FuncDecl:
				if t.Recv == nil {
					take(home, t.Name.Name, t, []ast.Node{t.Type, orNil(t.Body)}, "", t.Type)
					continue
				}
				name := baseName(t.Recv.List[0].Type)
				receiver := ""
				if len(t.Recv.List[0].Names) > 0 {
					receiver = t.Recv.List[0].Names[0].Name
				}
				r := s.record(from.module+"."+name, "class", from)
				r.Lines += s.line(t.End()) - s.line(t.Pos()) + 1
				if info := s.types[from.dir+"\x00"+name]; info != nil && info.name != r.Name {
					r.Uses[info.name]++
				}
				take(r, t.Name.Name, t, []ast.Node{t.Type, orNil(t.Body)}, receiver, t.Type)
			}
		}
		if len(values) > 0 {
			before := home.Dec
			take(home, "top level", from.tree, values, "", nil)
			if home.Dec == before {
				delete(home.Span, "top level")
				delete(home.Methods, "top level")
			}
		}
	}
	s.contracts()
}

func orNil(b *ast.BlockStmt) ast.Node {
	if b == nil {
		return &ast.BlockStmt{}
	}
	return b
}

func scan(root string, dirs []string) (out []*record, files int, bad []string) {
	s := &scanner{root: root, fset: token.NewFileSet(), types: map[string]*typeInfo{}, funcs: map[string]string{}, records: map[string]*record{}}
	if text, err := os.ReadFile(filepath.Join(root, "go.mod")); err == nil {
		if m := regexp.MustCompile(`(?m)^module\s+(\S+)`).FindSubmatch(text); m != nil {
			s.module = string(m[1])
		}
	}
	files, bad = s.read(dirs)
	s.declare()
	s.facts()
	findSigns(s)
	for _, name := range s.order {
		out = append(out, s.records[name])
	}
	return
}

func main() {
	if len(os.Args) < 4 {
		fmt.Fprintln(os.Stderr, "usage: scan_go ROOT OUT DIR [DIR ...]")
		os.Exit(2)
	}
	records, files, bad := scan(os.Args[1], os.Args[3:])
	text, err := json.Marshal(records)
	if err == nil {
		err = os.WriteFile(os.Args[2], text, 0o644)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	fmt.Printf("%d files, %d records, bad %d\n", files, len(records), len(bad))
	for _, one := range bad {
		fmt.Println(one)
	}
}
