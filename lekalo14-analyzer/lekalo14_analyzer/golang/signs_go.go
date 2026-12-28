// Signs of design patterns in Go: the shapes of one language, read from the facts.
package main

import (
	"encoding/json"
	"go/ast"
	"go/printer"
	"go/token"
	"sort"
	"strings"
)

// group is one sign: what kind of pattern, where it shows, and which parts take part.
type group struct {
	Kind  string   `json:"kind"`
	Name  string   `json:"name"`
	File  string   `json:"file"`
	Line  int      `json:"line"`
	Parts []string `json:"parts"`
}

// groupsByRecord holds the groups of every record by its full name while one scan runs.
var groupsByRecord = map[string][]group{}

// recordAlias hides the MarshalJSON of record from the embedded value.
type recordAlias record

// MarshalJSON writes the facts of a record and, when there are any, its groups.
func (r record) MarshalJSON() ([]byte, error) {
	return json.Marshal(struct {
		recordAlias
		Groups []group `json:"groups,omitempty"`
	}{recordAlias(r), groupsByRecord[r.Name]})
}

func sameStrings(a, b []string) bool {
	if len(a) != len(b) {
		return false
	}
	for i := range a {
		if a[i] != b[i] {
			return false
		}
	}
	return true
}

func uniqueSorted(one []string) []string {
	seen := map[string]bool{}
	out := make([]string, 0, len(one))
	for _, name := range one {
		if name == "" || seen[name] {
			continue
		}
		seen[name] = true
		out = append(out, name)
	}
	sort.Strings(out)
	return out
}

func dedupe(one []string) []string {
	seen := map[string]bool{}
	out := make([]string, 0, len(one))
	for _, name := range one {
		if name == "" || seen[name] {
			continue
		}
		seen[name] = true
		out = append(out, name)
	}
	return out
}

func addGroup(record, kind, name, file string, line int, parts []string) {
	if record == "" {
		return
	}
	parts = uniqueSorted(parts)
	if len(parts) == 0 {
		return
	}
	one := group{Kind: kind, Name: name, File: file, Line: line, Parts: parts}
	for _, old := range groupsByRecord[record] {
		if old.Kind == one.Kind && old.Name == one.Name && sameStrings(old.Parts, one.Parts) {
			return
		}
	}
	groupsByRecord[record] = append(groupsByRecord[record], one)
}

func sortGroups() {
	for record, list := range groupsByRecord {
		sort.Slice(list, func(i, j int) bool {
			if list[i].Kind != list[j].Kind {
				return list[i].Kind < list[j].Kind
			}
			if list[i].Name != list[j].Name {
				return list[i].Name < list[j].Name
			}
			if list[i].File != list[j].File {
				return list[i].File < list[j].File
			}
			if list[i].Line != list[j].Line {
				return list[i].Line < list[j].Line
			}
			return strings.Join(list[i].Parts, "\x00") < strings.Join(list[j].Parts, "\x00")
		})
		groupsByRecord[record] = list
	}
}

type fieldInfo struct {
	name     string
	typ      ast.Expr
	from     *source
	info     *typeInfo // the type itself, a pointer to it unwrapped
	direct   *typeInfo // only when the field has exactly that type, not a pointer or a slice
	slice    bool
	elem     *typeInfo // the type inside a slice or an array
	pointer  bool
	embedded bool
}

type methodInfo struct {
	name       string
	decl       *ast.FuncDecl
	from       *source
	line       int
	recv       string
	owner      *typeInfo
	ownerShort string
}

type funcInfo struct {
	name  string
	short string
	decl  *ast.FuncDecl
	from  *source
	line  int
}

type varInfo struct {
	name  string
	typ   ast.Expr
	value ast.Expr
	from  *source
	line  int
}

type bodyRef struct {
	decl      *ast.FuncDecl
	from      *source
	line      int
	short     string
	fullName  string
	recvType  *typeInfo
	recvName  string
	recvShort string
}

type signFinder struct {
	s          *scanner
	byName     map[string]*typeInfo
	structs    []*typeInfo
	ifaces     []*typeInfo
	fields     map[*typeInfo][]fieldInfo
	methods    map[*typeInfo][]methodInfo
	bodies     []*bodyRef
	funcsByDir map[string]*funcInfo
	vars       map[string]*varInfo
	varList    []*varInfo
}

// signStep is one sign of the language: it reads its facts over all types and answers its groups.
// A sign stands in its own file and enters itself into this list in its init(); the main file names no pattern.
type signStep func(*signFinder)

var goSigns []signStep

func findSigns(s *scanner) {
	groupsByRecord = map[string][]group{}
	sg := &signFinder{
		s:          s,
		byName:     map[string]*typeInfo{},
		fields:     map[*typeInfo][]fieldInfo{},
		methods:    map[*typeInfo][]methodInfo{},
		funcsByDir: map[string]*funcInfo{},
		vars:       map[string]*varInfo{},
	}
	sg.build()
	sg.decorators()
	sg.middleware()
	sg.composites()
	sg.singletons()
	sg.iterators()
	sg.strategies()
	sg.pipes()
	sg.visitors()
	sg.states()
	sg.stateFunctions()
	for _, one := range goSigns {
		one(sg)
	}
	oneNamePerClass()
	sortGroups()
}

func unwrapParen(e ast.Expr) ast.Expr {
	for {
		p, ok := e.(*ast.ParenExpr)
		if !ok {
			return e
		}
		e = p.X
	}
}

func countFields(f *ast.FieldList) int {
	if f == nil {
		return 0
	}
	n := 0
	for _, one := range f.List {
		if len(one.Names) == 0 {
			n++
			continue
		}
		n += len(one.Names)
	}
	return n
}

func firstFieldName(f *ast.FieldList) string {
	if f == nil || len(f.List) == 0 {
		return ""
	}
	if len(f.List[0].Names) > 0 {
		return f.List[0].Names[0].Name
	}
	return ""
}

func (sg *signFinder) typeInfoOf(e ast.Expr, from *source) *typeInfo {
	e = unwrapParen(e)
	for {
		switch t := e.(type) {
		case *ast.StarExpr:
			e = unwrapParen(t.X)
		default:
			goto done
		}
	}
done:
	name := baseName(e)
	if name == "" {
		return nil
	}
	return sg.s.typeOf(name, from)
}

func (sg *signFinder) build() {
	for _, t := range sg.s.types {
		sg.byName[t.name] = t
		switch st := t.spec.Type.(type) {
		case *ast.StructType:
			sg.structs = append(sg.structs, t)
			for _, f := range st.Fields.List {
				names := f.Names
				embedded := len(names) == 0
				if embedded {
					names = []*ast.Ident{ast.NewIdent(baseName(f.Type))}
				}
				for _, n := range names {
					if n == nil || n.Name == "" {
						continue
					}
					info := sg.typeInfoOf(f.Type, t.from)
					fi := fieldInfo{name: n.Name, typ: f.Type, from: t.from, info: info, embedded: embedded}
					switch ft := unwrapParen(f.Type).(type) {
					case *ast.StarExpr:
						fi.pointer = true
					case *ast.ArrayType:
						if ft.Len == nil {
							fi.slice = true
						}
						fi.elem = sg.typeInfoOf(ft.Elt, t.from)
					default:
						fi.direct = info
					}
					sg.fields[t] = append(sg.fields[t], fi)
				}
			}
		case *ast.InterfaceType:
			sg.ifaces = append(sg.ifaces, t)
		}
	}
	sort.Slice(sg.structs, func(i, j int) bool { return sg.structs[i].name < sg.structs[j].name })
	for _, from := range sg.s.sources {
		for _, d := range from.tree.Decls {
			switch one := d.(type) {
			case *ast.FuncDecl:
				if one.Recv == nil {
					fi := &funcInfo{name: from.module + "." + one.Name.Name, short: one.Name.Name, decl: one, from: from, line: sg.s.line(one.Pos())}
					sg.funcsByDir[from.dir+"\x00"+one.Name.Name] = fi
					sg.bodies = append(sg.bodies, &bodyRef{decl: one, from: from, line: fi.line, short: fi.short, fullName: fi.name})
					continue
				}
				recvShort := baseName(one.Recv.List[0].Type)
				owner := sg.s.typeOf(recvShort, from)
				recvName := ""
				if len(one.Recv.List[0].Names) > 0 {
					recvName = one.Recv.List[0].Names[0].Name
				}
				md := methodInfo{name: one.Name.Name, decl: one, from: from, line: sg.s.line(one.Pos()), recv: recvName, owner: owner, ownerShort: recvShort}
				if owner != nil {
					sg.methods[owner] = append(sg.methods[owner], md)
				}
				full := from.module + "." + recvShort + "." + one.Name.Name
				sg.bodies = append(sg.bodies, &bodyRef{decl: one, from: from, line: md.line, short: one.Name.Name, fullName: full, recvType: owner, recvName: recvName, recvShort: recvShort})
			case *ast.GenDecl:
				if one.Tok != token.VAR {
					continue
				}
				for _, spec := range one.Specs {
					vs := spec.(*ast.ValueSpec)
					for i, n := range vs.Names {
						vi := &varInfo{name: n.Name, typ: vs.Type, from: from, line: sg.s.line(n.Pos())}
						if len(vs.Values) == len(vs.Names) {
							vi.value = vs.Values[i]
						}
						sg.vars[from.dir+"\x00"+vi.name] = vi
						sg.varList = append(sg.varList, vi)
					}
				}
			}
		}
	}
	sort.Slice(sg.bodies, func(i, j int) bool {
		if sg.bodies[i].from.rel != sg.bodies[j].from.rel {
			return sg.bodies[i].from.rel < sg.bodies[j].from.rel
		}
		return sg.bodies[i].line < sg.bodies[j].line
	})
}

func (sg *signFinder) lookupVar(from *source, name string) *varInfo {
	return sg.vars[from.dir+"\x00"+name]
}

func (sg *signFinder) methodByName(t *typeInfo, name string) *methodInfo {
	if t == nil {
		return nil
	}
	for i := range sg.methods[t] {
		if sg.methods[t][i].name == name {
			return &sg.methods[t][i]
		}
	}
	for _, f := range sg.fields[t] {
		if f.embedded && f.info != nil {
			if md := sg.methodByName(f.info, name); md != nil {
				return md
			}
		}
	}
	return nil
}

func (sg *signFinder) methodFullName(md *methodInfo) string {
	return md.from.module + "." + md.ownerShort + "." + md.name
}

func (sg *signFinder) ifaceMethods(t *typeInfo) map[string]bool {
	all, _ := sg.s.allMethods(t, map[*typeInfo]bool{})
	out := map[string]bool{}
	for n := range all {
		out[n] = true
	}
	return out
}

func (sg *signFinder) isRaise(st ast.Stmt) bool {
	e, ok := st.(*ast.ExprStmt)
	if !ok {
		return false
	}
	c, ok := e.X.(*ast.CallExpr)
	if !ok {
		return false
	}
	id, ok := c.Fun.(*ast.Ident)
	return ok && id.Name == "panic"
}

func (sg *signFinder) isPlain(e ast.Expr) bool {
	e = unwrapParen(e)
	if _, ok := e.(*ast.BasicLit); ok {
		return true
	}
	id, ok := e.(*ast.Ident)
	return ok && (id.Name == "nil" || id.Name == "true" || id.Name == "false")
}

func (sg *signFinder) holds(nodes []ast.Node, target *ast.CallExpr) bool {
	for _, n := range nodes {
		found := false
		ast.Inspect(n, func(x ast.Node) bool {
			if x == target {
				found = true
				return false
			}
			return true
		})
		if found {
			return true
		}
	}
	return false
}

func (sg *signFinder) passes(nodes []ast.Node, method string) bool {
	for _, n := range nodes {
		found := false
		ast.Inspect(n, func(x ast.Node) bool {
			if c, ok := x.(*ast.CallExpr); ok {
				if sel, ok := c.Fun.(*ast.SelectorExpr); ok && sel.Sel.Name == method {
					found = true
					return false
				}
			}
			return true
		})
		if found {
			return true
		}
	}
	return false
}

func stmtNodes(list []ast.Stmt) []ast.Node {
	out := make([]ast.Node, len(list))
	for i, one := range list {
		out[i] = one
	}
	return out
}

func (sg *signFinder) isKept(e ast.Expr, recv string) bool {
	e = unwrapParen(e)
	for {
		switch t := e.(type) {
		case *ast.IndexExpr:
			e = unwrapParen(t.X)
		case *ast.IndexListExpr:
			e = unwrapParen(t.X)
		default:
			goto done
		}
	}
done:
	sel, ok := e.(*ast.SelectorExpr)
	if !ok {
		return false
	}
	id, ok := sel.X.(*ast.Ident)
	return ok && id.Name == recv
}

func (sg *signFinder) ifRest(ifs *ast.IfStmt, steps []ast.Stmt, i int) []ast.Node {
	if ifs.Else != nil {
		switch e := ifs.Else.(type) {
		case *ast.BlockStmt:
			if len(e.List) > 0 {
				return stmtNodes(e.List)
			}
		case *ast.IfStmt:
			return []ast.Node{e}
		}
	}
	if i+1 < len(steps) {
		return stmtNodes(steps[i+1:])
	}
	return nil
}

// wayOf says how a wrapper method treats the call it forwards, as in the Python signs.
func (sg *signFinder) wayOf(steps []ast.Stmt, call *ast.CallExpr, recv, method string) string {
	for i, step := range steps {
		if ifs, ok := step.(*ast.IfStmt); ok && sg.holds(stmtNodes(ifs.Body.List), call) {
			keeps := false
			ast.Inspect(ifs.Body, func(x ast.Node) bool {
				if a, ok := x.(*ast.AssignStmt); ok && len(a.Lhs) > 0 && len(a.Rhs) > 0 {
					for _, lhs := range a.Lhs {
						if sg.isKept(lhs, recv) && sg.holds([]ast.Node{a.Rhs[0]}, call) {
							keeps = true
						}
					}
				}
				return true
			})
			tried := false
			if un, ok := ifs.Cond.(*ast.UnaryExpr); ok && un.Op == token.NOT {
				if c, ok := un.X.(*ast.CallExpr); ok {
					if sel, ok := c.Fun.(*ast.SelectorExpr); ok {
						if id, ok := sel.X.(*ast.Ident); ok && id.Name == recv {
							tried = true
						}
					}
				}
			}
			alone := len(steps) == 1 && ifs.Else == nil && !tried
			rest := sg.ifRest(ifs, steps, i)
			if keeps || alone {
				return "proxy"
			}
			if sg.passes(rest, method) {
				return "decorator"
			}
			return "chain_of_responsibility"
		}
		if sg.holds([]ast.Node{step}, call) {
			return "decorator"
		}
		var last ast.Stmt
		if ifs, ok := step.(*ast.IfStmt); ok && !sg.passes([]ast.Node{ifs}, method) {
			if n := len(ifs.Body.List); n > 0 {
				last = ifs.Body.List[n-1]
			}
		}
		if last != nil {
			if sg.isRaise(last) {
				return "proxy"
			}
			if ret, ok := last.(*ast.ReturnStmt); ok {
				if len(ret.Results) == 0 {
					return "proxy"
				}
				lastVal := ret.Results[len(ret.Results)-1]
				if sg.isPlain(lastVal) || sg.isKept(lastVal, recv) {
					return "proxy"
				}
				return "chain_of_responsibility"
			}
		}
	}
	return "decorator"
}

type signRow struct {
	kind       string
	iface      *typeInfo
	structType *typeInfo
	file       string
	line       int
	methods    map[string]bool
}

func (sg *signFinder) decorators() {
	type key struct {
		st    *typeInfo
		iface *typeInfo
	}
	per := map[key]*signRow{}
	for _, t := range sg.structs {
		r := sg.s.records[t.name]
		if r == nil {
			continue
		}
		for _, ifaceName := range r.Impl {
			it := sg.byName[ifaceName]
			if it == nil || !isInterface(it) {
				continue
			}
			fieldNames := map[string]bool{}
			for _, f := range sg.fields[t] {
				if f.direct == it {
					fieldNames[f.name] = true
				}
			}
			if len(fieldNames) == 0 {
				continue
			}
			ways := map[string]bool{}
			same := map[string]bool{}
			held := map[string]bool{}
			var firstFile string
			firstLine := 0
			for _, md := range sg.methods[t] {
				if md.decl.Body == nil || md.recv == "" {
					continue
				}
				ast.Inspect(md.decl.Body, func(n ast.Node) bool {
					call, ok := n.(*ast.CallExpr)
					if !ok {
						return true
					}
					sel, ok := call.Fun.(*ast.SelectorExpr)
					if !ok || sel.Sel.Name != md.name {
						return true
					}
					fsel, ok := sel.X.(*ast.SelectorExpr)
					if !ok {
						return true
					}
					id, ok := fsel.X.(*ast.Ident)
					if !ok || id.Name != md.recv || !fieldNames[fsel.Sel.Name] {
						return true
					}
					held[fsel.Sel.Name] = true
					same[md.name] = true
					ways[sg.wayOf(md.decl.Body.List, call, md.recv, md.name)] = true
					if firstLine == 0 {
						firstFile = md.from.rel
						firstLine = sg.s.line(call.Pos())
					}
					return true
				})
			}
			if len(held) != 1 || len(ways) == 0 {
				continue
			}
			can := sg.ifaceMethods(it)
			if len(same) > 0 && 2*len(same) < len(can) {
				continue
			}
			kind := "decorator"
			if !ways["decorator"] {
				if ways["chain_of_responsibility"] {
					kind = "chain_of_responsibility"
				} else {
					kind = "proxy"
				}
			}
			per[key{t, it}] = &signRow{kind: kind, iface: it, structType: t, file: firstFile, line: firstLine, methods: same}
		}
	}
	type gkey struct {
		kind  string
		iface *typeInfo
	}
	groups := map[gkey][]*signRow{}
	for _, row := range per {
		groups[gkey{row.kind, row.iface}] = append(groups[gkey{row.kind, row.iface}], row)
	}
	for k, rows := range groups {
		sort.Slice(rows, func(i, j int) bool { return rows[i].structType.name < rows[j].structType.name })
		parts := make([]string, 0, len(rows))
		for _, row := range rows {
			parts = append(parts, row.structType.name)
		}
		first := rows[0]
		addGroup(first.structType.name, k.kind, k.iface.name, first.file, first.line, parts)
	}
}

func (sg *signFinder) callsParam(body *ast.BlockStmt, param string) bool {
	if body == nil {
		return false
	}
	found := false
	ast.Inspect(body, func(n ast.Node) bool {
		call, ok := n.(*ast.CallExpr)
		if !ok {
			return true
		}
		switch f := call.Fun.(type) {
		case *ast.Ident:
			if f.Name == param {
				found = true
			}
		case *ast.SelectorExpr:
			if id, ok := f.X.(*ast.Ident); ok && id.Name == param {
				found = true
			}
		}
		return !found
	})
	return found
}

func (sg *signFinder) paramAssigned(body *ast.BlockStmt, param string) bool {
	found := false
	ast.Inspect(body, func(n ast.Node) bool {
		if found {
			return false
		}
		switch x := n.(type) {
		case *ast.FuncLit:
			return false
		case *ast.AssignStmt:
			for _, lhs := range x.Lhs {
				if id, ok := lhs.(*ast.Ident); ok && id.Name == param {
					found = true
					return false
				}
			}
		case *ast.ValueSpec:
			for _, name := range x.Names {
				if name.Name == param {
					found = true
					return false
				}
			}
		}
		return true
	})
	return found
}

func funcLitOf(e ast.Expr) *ast.FuncLit {
	e = unwrapParen(e)
	if fl, ok := e.(*ast.FuncLit); ok {
		return fl
	}
	if call, ok := e.(*ast.CallExpr); ok && len(call.Args) == 1 {
		if fl, ok := unwrapParen(call.Args[0]).(*ast.FuncLit); ok {
			return fl
		}
	}
	return nil
}

func (sg *signFinder) funcLitCallsParam(fl *ast.FuncLit, param string) bool {
	if fl == nil {
		return false
	}
	if fl.Type.Params != nil {
		for _, p := range fl.Type.Params.List {
			for _, n := range p.Names {
				if n.Name == param {
					return false
				}
			}
		}
	}
	shadow := false
	ast.Inspect(fl.Body, func(n ast.Node) bool {
		if shadow {
			return false
		}
		switch x := n.(type) {
		case *ast.AssignStmt:
			if x.Tok == token.DEFINE {
				for _, lhs := range x.Lhs {
					if id, ok := lhs.(*ast.Ident); ok && id.Name == param {
						shadow = true
						return false
					}
				}
			}
		case *ast.ValueSpec:
			for _, name := range x.Names {
				if name.Name == param {
					shadow = true
					return false
				}
			}
		}
		return true
	})
	if shadow {
		return false
	}
	return sg.callsParam(fl.Body, param)
}

func (sg *signFinder) exprReturnsFuncCalling(e ast.Expr, param string, funcs map[string]*ast.FuncLit) bool {
	e = unwrapParen(e)
	switch x := e.(type) {
	case *ast.FuncLit:
		return sg.funcLitCallsParam(x, param)
	case *ast.Ident:
		if fl := funcs[x.Name]; fl != nil {
			return sg.funcLitCallsParam(fl, param)
		}
	case *ast.CallExpr:
		for _, arg := range x.Args {
			if sg.exprReturnsFuncCalling(arg, param, funcs) {
				return true
			}
		}
	}
	return false
}

func (sg *signFinder) returnsFuncCalling(decl *ast.FuncDecl, param string) bool {
	if sg.paramAssigned(decl.Body, param) {
		return false
	}
	funcs := map[string]*ast.FuncLit{}
	ast.Inspect(decl.Body, func(n ast.Node) bool {
		switch x := n.(type) {
		case *ast.AssignStmt:
			if len(x.Lhs) == len(x.Rhs) {
				for i, lhs := range x.Lhs {
					id, ok := lhs.(*ast.Ident)
					if !ok {
						continue
					}
					if fl := funcLitOf(x.Rhs[i]); fl != nil {
						funcs[id.Name] = fl
					} else {
						delete(funcs, id.Name)
					}
				}
			} else if len(x.Rhs) == 1 && len(x.Lhs) > 0 {
				fl := funcLitOf(x.Rhs[0])
				for _, lhs := range x.Lhs {
					id, ok := lhs.(*ast.Ident)
					if !ok {
						continue
					}
					if fl != nil {
						funcs[id.Name] = fl
					} else {
						delete(funcs, id.Name)
					}
				}
			}
		case *ast.ValueSpec:
			for i, name := range x.Names {
				var fl *ast.FuncLit
				if len(x.Values) == len(x.Names) {
					fl = funcLitOf(x.Values[i])
				} else if len(x.Values) == 1 && len(x.Names) > 1 && i == 0 {
					fl = funcLitOf(x.Values[0])
				}
				if fl != nil {
					funcs[name.Name] = fl
				} else {
					delete(funcs, name.Name)
				}
			}
		}
		return true
	})
	found := false
	ast.Inspect(decl.Body, func(n ast.Node) bool {
		ret, ok := n.(*ast.ReturnStmt)
		if !ok {
			return true
		}
		for _, res := range ret.Results {
			if sg.exprReturnsFuncCalling(res, param, funcs) {
				found = true
				return false
			}
		}
		return !found
	})
	return found
}

func (sg *signFinder) typeName(e ast.Expr, from *source) string {
	if t := sg.typeInfoOf(e, from); t != nil {
		return t.name
	}
	if sel, ok := unwrapParen(e).(*ast.SelectorExpr); ok {
		if id, ok := sel.X.(*ast.Ident); ok {
			if p, ok := from.imports[id.Name]; ok {
				return p + "." + sel.Sel.Name
			}
		}
	}
	return sg.s.typeText(e, from)
}

func (sg *signFinder) middleware() {
	byType := map[string][]*funcInfo{}
	for _, b := range sg.bodies {
		if b.decl.Recv != nil || b.decl.Body == nil {
			continue
		}
		if countFields(b.decl.Type.Params) != 1 || countFields(b.decl.Type.Results) != 1 {
			continue
		}
		param := firstFieldName(b.decl.Type.Params)
		if param == "" {
			continue
		}
		pt := sg.typeName(b.decl.Type.Params.List[0].Type, b.from)
		rt := sg.typeName(b.decl.Type.Results.List[0].Type, b.from)
		if pt == "" || pt != rt {
			continue
		}
		if !sg.returnsFuncCalling(b.decl, param) {
			continue
		}
		byType[pt] = append(byType[pt], &funcInfo{name: b.fullName, short: b.short, decl: b.decl, from: b.from, line: b.line})
	}
	for typ, list := range byType {
		if len(list) < 3 {
			continue
		}
		sort.Slice(list, func(i, j int) bool { return list[i].name < list[j].name })
		parts := make([]string, 0, len(list))
		for _, fn := range list {
			parts = append(parts, fn.name)
		}
		first := list[0]
		rec := sg.s.records[first.from.module]
		if rec == nil {
			continue
		}
		addGroup(rec.Name, "decorator", typ, first.from.rel, first.line, parts)
	}
}

func (sg *signFinder) exprText(e ast.Expr) string {
	var b strings.Builder
	_ = printer.Fprint(&b, sg.s.fset, e)
	return b.String()
}

func (sg *signFinder) bodyCallsOn(body ast.Node, name, method string) bool {
	found := false
	ast.Inspect(body, func(n ast.Node) bool {
		call, ok := n.(*ast.CallExpr)
		if !ok {
			return true
		}
		sel, ok := call.Fun.(*ast.SelectorExpr)
		if !ok || sel.Sel.Name != method {
			return true
		}
		if id, ok := sel.X.(*ast.Ident); ok && id.Name == name {
			found = true
			return false
		}
		return true
	})
	return found
}

func (sg *signFinder) bodyCallsOnIndex(body ast.Node, recv, field, method string) bool {
	found := false
	ast.Inspect(body, func(n ast.Node) bool {
		call, ok := n.(*ast.CallExpr)
		if !ok {
			return true
		}
		sel, ok := call.Fun.(*ast.SelectorExpr)
		if !ok || sel.Sel.Name != method {
			return true
		}
		idx, ok := sel.X.(*ast.IndexExpr)
		if !ok {
			return true
		}
		fs, ok := idx.X.(*ast.SelectorExpr)
		if !ok {
			return true
		}
		if id, ok := fs.X.(*ast.Ident); ok && id.Name == recv && fs.Sel.Name == field {
			found = true
			return false
		}
		return true
	})
	return found
}

func (sg *signFinder) composites() {
	type key struct {
		st    *typeInfo
		iface *typeInfo
	}
	per := map[key]*signRow{}
	for _, t := range sg.structs {
		r := sg.s.records[t.name]
		if r == nil {
			continue
		}
		for _, ifaceName := range r.Impl {
			it := sg.byName[ifaceName]
			if it == nil || !isInterface(it) {
				continue
			}
			sliceFields := map[string]bool{}
			for _, f := range sg.fields[t] {
				if f.slice && f.elem == it {
					sliceFields[f.name] = true
				}
			}
			if len(sliceFields) == 0 {
				continue
			}
			for _, md := range sg.methods[t] {
				if md.decl.Body == nil || md.recv == "" {
					continue
				}
				found := false
				ast.Inspect(md.decl.Body, func(n ast.Node) bool {
					rs, ok := n.(*ast.RangeStmt)
					if !ok {
						return true
					}
					fs, ok := rs.X.(*ast.SelectorExpr)
					if !ok {
						return true
					}
					id, ok := fs.X.(*ast.Ident)
					if !ok || id.Name != md.recv || !sliceFields[fs.Sel.Name] {
						return true
					}
					if rs.Value != nil {
						if id, ok := rs.Value.(*ast.Ident); ok && sg.bodyCallsOn(rs.Body, id.Name, md.name) {
							found = true
							return false
						}
					} else if sg.bodyCallsOnIndex(rs.Body, md.recv, fs.Sel.Name, md.name) {
						found = true
						return false
					}
					return true
				})
				if found {
					k := key{t, it}
					if _, ok := per[k]; !ok {
						per[k] = &signRow{kind: "composite", iface: it, structType: t, file: md.from.rel, line: md.line}
					}
					break
				}
			}
		}
	}
	groups := map[*typeInfo][]*signRow{}
	for _, row := range per {
		groups[row.iface] = append(groups[row.iface], row)
	}
	for it, rows := range groups {
		sort.Slice(rows, func(i, j int) bool { return rows[i].structType.name < rows[j].structType.name })
		parts := make([]string, 0, len(rows))
		for _, row := range rows {
			parts = append(parts, row.structType.name)
		}
		first := rows[0]
		addGroup(first.structType.name, "composite", it.name, first.file, first.line, parts)
	}
}

func (sg *signFinder) isSyncOnceExpr(e ast.Expr, from *source) bool {
	e = unwrapParen(e)
	for {
		switch t := e.(type) {
		case *ast.StarExpr:
			e = unwrapParen(t.X)
		case *ast.UnaryExpr:
			if t.Op != token.AND {
				return false
			}
			e = unwrapParen(t.X)
		case *ast.CompositeLit:
			if t.Type == nil {
				return false
			}
			e = unwrapParen(t.Type)
		case *ast.CallExpr:
			id, ok := t.Fun.(*ast.Ident)
			if !ok || id.Name != "new" || len(t.Args) != 1 {
				return false
			}
			e = unwrapParen(t.Args[0])
		default:
			goto done
		}
	}
done:
	sel, ok := e.(*ast.SelectorExpr)
	if !ok || sel.Sel.Name != "Once" {
		return false
	}
	id, ok := sel.X.(*ast.Ident)
	if !ok {
		return false
	}
	p, ok := from.imports[id.Name]
	return ok && p == "sync"
}

func (sg *signFinder) isSyncOnceVar(v *varInfo) bool {
	if v.typ != nil {
		return sg.isSyncOnceExpr(v.typ, v.from)
	}
	return v.value != nil && sg.isSyncOnceExpr(v.value, v.from)
}

func (sg *signFinder) bodyRecordName(b *bodyRef) string {
	if b.recvType != nil {
		return b.from.module + "." + b.recvShort
	}
	return b.from.module
}

func (sg *signFinder) returnsVar(b *bodyRef, v *varInfo) bool {
	found := false
	ast.Inspect(b.decl.Body, func(n ast.Node) bool {
		if _, ok := n.(*ast.FuncLit); ok {
			return false
		}
		ret, ok := n.(*ast.ReturnStmt)
		if !ok {
			return true
		}
		for _, res := range ret.Results {
			ast.Inspect(res, func(x ast.Node) bool {
				if id, ok := x.(*ast.Ident); ok {
					if got := sg.lookupVar(b.from, id.Name); got == v {
						found = true
						return false
					}
				}
				return true
			})
		}
		return !found
	})
	return found
}

func (sg *signFinder) singletons() {
	type hit struct {
		v    *varInfo
		from *source
		line int
	}
	var hits []hit
	for _, b := range sg.bodies {
		if b.decl.Body == nil {
			continue
		}
		ast.Inspect(b.decl.Body, func(n ast.Node) bool {
			call, ok := n.(*ast.CallExpr)
			if !ok {
				return true
			}
			sel, ok := call.Fun.(*ast.SelectorExpr)
			if !ok || sel.Sel.Name != "Do" || len(call.Args) != 1 {
				return true
			}
			id, ok := sel.X.(*ast.Ident)
			if !ok {
				return true
			}
			once := sg.lookupVar(b.from, id.Name)
			if once == nil || !sg.isSyncOnceVar(once) {
				return true
			}
			fl, ok := call.Args[0].(*ast.FuncLit)
			if !ok {
				return true
			}
			ast.Inspect(fl.Body, func(x ast.Node) bool {
				a, ok := x.(*ast.AssignStmt)
				if !ok {
					return true
				}
				for _, lhs := range a.Lhs {
					vid, ok := lhs.(*ast.Ident)
					if !ok {
						continue
					}
					v := sg.lookupVar(b.from, vid.Name)
					if v == nil || v == once {
						continue
					}
					hits = append(hits, hit{v: v, from: b.from, line: sg.s.line(a.Pos())})
				}
				return true
			})
			return true
		})
	}
	type made struct {
		v    *varInfo
		from *source
		line int
	}
	madeBy := map[*varInfo]*made{}
	var order []*varInfo
	for _, h := range hits {
		if _, ok := madeBy[h.v]; !ok {
			madeBy[h.v] = &made{v: h.v, from: h.from, line: h.line}
			order = append(order, h.v)
		}
	}
	for _, v := range order {
		var givers []*bodyRef
		for _, b := range sg.bodies {
			if b.decl.Body == nil || b.from.dir != v.from.dir {
				continue
			}
			if sg.returnsVar(b, v) {
				givers = append(givers, b)
			}
		}
		if len(givers) != 1 {
			continue
		}
		h := madeBy[v]
		if t := sg.typeInfoOf(v.typ, v.from); t != nil && !isInterface(t) && sg.s.records[t.name] != nil {
			addGroup(t.name, "singleton", t.name, h.from.rel, h.line, []string{t.name})
			continue
		}
		giver := givers[0]
		name := giver.fullName
		addGroup(sg.bodyRecordName(giver), "singleton", name, h.from.rel, h.line, []string{name})
	}
}

func (sg *signFinder) funcResult(fn *funcInfo) *typeInfo {
	if fn == nil || fn.decl.Type.Results == nil || len(fn.decl.Type.Results.List) == 0 {
		return nil
	}
	return sg.typeInfoOf(fn.decl.Type.Results.List[0].Type, fn.from)
}

func (sg *signFinder) methodResult(md *methodInfo) *typeInfo {
	if md == nil || md.decl.Type.Results == nil || len(md.decl.Type.Results.List) == 0 {
		return nil
	}
	return sg.typeInfoOf(md.decl.Type.Results.List[0].Type, md.from)
}

func (sg *signFinder) fieldType(t *typeInfo, name string) *typeInfo {
	if t == nil {
		return nil
	}
	for _, f := range sg.fields[t] {
		if f.name == name {
			return f.info
		}
	}
	for _, f := range sg.fields[t] {
		if f.embedded && f.info != nil {
			if got := sg.fieldType(f.info, name); got != nil {
				return got
			}
		}
	}
	return nil
}

func (sg *signFinder) inferType(e ast.Expr, env map[string]*typeInfo, from *source) *typeInfo {
	if e == nil {
		return nil
	}
	e = unwrapParen(e)
	switch t := e.(type) {
	case *ast.Ident:
		return env[t.Name]
	case *ast.StarExpr:
		return sg.inferType(t.X, env, from)
	case *ast.UnaryExpr:
		if t.Op == token.AND {
			return sg.inferType(t.X, env, from)
		}
	case *ast.CompositeLit:
		return sg.typeInfoOf(t.Type, from)
	case *ast.SelectorExpr:
		if id, ok := t.X.(*ast.Ident); ok {
			if _, ok := from.imports[id.Name]; ok {
				return nil
			}
			if base := env[id.Name]; base != nil {
				return sg.fieldType(base, t.Sel.Name)
			}
		}
		if base := sg.inferType(t.X, env, from); base != nil {
			return sg.fieldType(base, t.Sel.Name)
		}
	case *ast.CallExpr:
		if id, ok := t.Fun.(*ast.Ident); ok {
			if id.Name == "new" && len(t.Args) == 1 {
				return sg.typeInfoOf(t.Args[0], from)
			}
			if id.Name == "make" {
				return nil
			}
			if local := sg.s.typeOf(id.Name, from); local != nil {
				return local
			}
			if fn := sg.funcsByDir[from.dir+"\x00"+id.Name]; fn != nil {
				return sg.funcResult(fn)
			}
			return nil
		}
		if sel, ok := t.Fun.(*ast.SelectorExpr); ok {
			if id, ok := sel.X.(*ast.Ident); ok {
				if p, ok := from.imports[id.Name]; ok {
					if dir, local := sg.s.localDir(p); local {
						if fn := sg.funcsByDir[dir+"\x00"+sel.Sel.Name]; fn != nil {
							return sg.funcResult(fn)
						}
					}
					return nil
				}
			}
			if base := sg.inferType(sel.X, env, from); base != nil {
				if md := sg.methodByName(base, sel.Sel.Name); md != nil {
					return sg.methodResult(md)
				}
			}
		}
	case *ast.TypeAssertExpr:
		return sg.typeInfoOf(t.Type, from)
	}
	return nil
}

func (sg *signFinder) envOf(b *bodyRef) map[string]*typeInfo {
	env := map[string]*typeInfo{}
	if b.recvType != nil && b.recvName != "" {
		env[b.recvName] = b.recvType
	}
	if b.decl.Type.Params != nil {
		for _, p := range b.decl.Type.Params.List {
			t := sg.typeInfoOf(p.Type, b.from)
			if t == nil {
				continue
			}
			for _, n := range p.Names {
				env[n.Name] = t
			}
		}
	}
	set := func(id *ast.Ident, t *typeInfo) bool {
		if id == nil || t == nil || env[id.Name] == t {
			return false
		}
		env[id.Name] = t
		return true
	}
	for pass := 0; pass < 5; pass++ {
		changed := false
		ast.Inspect(b.decl.Body, func(n ast.Node) bool {
			switch x := n.(type) {
			case *ast.AssignStmt:
				if len(x.Lhs) == len(x.Rhs) {
					for i, lhs := range x.Lhs {
						if id, ok := lhs.(*ast.Ident); ok {
							if set(id, sg.inferType(x.Rhs[i], env, b.from)) {
								changed = true
							}
						}
					}
				} else if len(x.Rhs) == 1 && len(x.Lhs) > 0 {
					if id, ok := x.Lhs[0].(*ast.Ident); ok {
						if set(id, sg.inferType(x.Rhs[0], env, b.from)) {
							changed = true
						}
					}
				}
			case *ast.ValueSpec:
				for i, name := range x.Names {
					var t *typeInfo
					if x.Type != nil {
						t = sg.typeInfoOf(x.Type, b.from)
					} else if len(x.Values) == len(x.Names) {
						t = sg.inferType(x.Values[i], env, b.from)
					} else if len(x.Values) == 1 && len(x.Names) > 1 && i == 0 {
						t = sg.inferType(x.Values[0], env, b.from)
					}
					if set(name, t) {
						changed = true
					}
				}
			}
			return true
		})
		if !changed {
			break
		}
	}
	return env
}

func (sg *signFinder) isNextMethod(md *methodInfo) bool {
	if md == nil || md.name != "Next" || md.decl.Body == nil {
		return false
	}
	if countFields(md.decl.Type.Params) != 0 || countFields(md.decl.Type.Results) != 1 {
		return false
	}
	if md.decl.Type.Results == nil || len(md.decl.Type.Results.List) == 0 {
		return false
	}
	return sg.s.typeText(md.decl.Type.Results.List[0].Type, md.from) == "bool"
}

func (sg *signFinder) isValueMethod(md *methodInfo) bool {
	if md == nil || md.decl.Body == nil || md.recv == "" {
		return false
	}
	if countFields(md.decl.Type.Params) != 0 || countFields(md.decl.Type.Results) != 1 {
		return false
	}
	found := false
	ast.Inspect(md.decl.Body, func(n ast.Node) bool {
		ret, ok := n.(*ast.ReturnStmt)
		if !ok {
			return true
		}
		for _, res := range ret.Results {
			ast.Inspect(res, func(x ast.Node) bool {
				if sel, ok := x.(*ast.SelectorExpr); ok {
					if id, ok := sel.X.(*ast.Ident); ok && id.Name == md.recv {
						found = true
						return false
					}
				}
				return true
			})
		}
		return !found
	})
	return found
}

func (sg *signFinder) valueMethods(t *typeInfo) map[string]bool {
	out := map[string]bool{}
	for i := range sg.methods[t] {
		md := &sg.methods[t][i]
		if md.name != "Next" && sg.isValueMethod(md) {
			out[md.name] = true
		}
	}
	return out
}

func (sg *signFinder) isIterSeqType(e ast.Expr, from *source) bool {
	e = unwrapParen(e)
	for {
		switch t := e.(type) {
		case *ast.IndexExpr:
			e = unwrapParen(t.X)
		case *ast.IndexListExpr:
			e = unwrapParen(t.X)
		default:
			goto done
		}
	}
done:
	sel, ok := e.(*ast.SelectorExpr)
	if !ok || (sel.Sel.Name != "Seq" && sel.Sel.Name != "Seq2") {
		return false
	}
	id, ok := sel.X.(*ast.Ident)
	if !ok {
		return false
	}
	p, ok := from.imports[id.Name]
	return ok && p == "iter"
}

func (sg *signFinder) methodReturnsIterSeq(md *methodInfo) bool {
	if md == nil || md.decl.Type.Results == nil {
		return false
	}
	for _, r := range md.decl.Type.Results.List {
		if sg.isIterSeqType(r.Type, md.from) {
			return true
		}
	}
	return false
}

func (sg *signFinder) nextCall(e ast.Expr) *ast.CallExpr {
	if e == nil {
		return nil
	}
	c, ok := unwrapParen(e).(*ast.CallExpr)
	if !ok {
		return nil
	}
	sel, ok := c.Fun.(*ast.SelectorExpr)
	if !ok || sel.Sel.Name != "Next" {
		return nil
	}
	return c
}

func (sg *signFinder) nextCallStmt(st ast.Stmt) *ast.CallExpr {
	e, ok := st.(*ast.ExprStmt)
	if !ok {
		return nil
	}
	return sg.nextCall(e.X)
}

func (sg *signFinder) allTypes() []*typeInfo {
	out := make([]*typeInfo, 0, len(sg.s.types))
	for _, t := range sg.s.types {
		out = append(out, t)
	}
	sort.Slice(out, func(i, j int) bool { return out[i].name < out[j].name })
	return out
}

func (sg *signFinder) iterators() {
	found := map[*typeInfo]*methodInfo{}
	for _, t := range sg.allTypes() {
		if isInterface(t) {
			continue
		}
		for i := range sg.methods[t] {
			md := &sg.methods[t][i]
			if sg.methodReturnsIterSeq(md) {
				if _, ok := found[t]; !ok {
					found[t] = md
				}
			}
		}
	}
	candidates := map[*typeInfo]*methodInfo{}
	values := map[*typeInfo]map[string]bool{}
	for _, t := range sg.allTypes() {
		if isInterface(t) {
			continue
		}
		md := sg.methodByName(t, "Next")
		if !sg.isNextMethod(md) {
			continue
		}
		vals := sg.valueMethods(t)
		if len(vals) == 0 {
			continue
		}
		candidates[t] = md
		values[t] = vals
	}
	for _, b := range sg.bodies {
		if b.decl.Body == nil || len(candidates) == 0 {
			continue
		}
		env := sg.envOf(b)
		ast.Inspect(b.decl.Body, func(n ast.Node) bool {
			fs, ok := n.(*ast.ForStmt)
			if !ok {
				return true
			}
			call := sg.nextCall(fs.Cond)
			if call == nil {
				call = sg.nextCallStmt(fs.Post)
			}
			if call == nil {
				return true
			}
			sel := call.Fun.(*ast.SelectorExpr)
			t := sg.inferType(sel.X, env, b.from)
			if t == nil {
				return true
			}
			nextMd, ok := candidates[t]
			if !ok {
				return true
			}
			key := sg.exprText(sel.X)
			used := false
			ast.Inspect(fs.Body, func(x ast.Node) bool {
				c, ok := x.(*ast.CallExpr)
				if !ok {
					return true
				}
				s, ok := c.Fun.(*ast.SelectorExpr)
				if !ok || !values[t][s.Sel.Name] || sg.exprText(s.X) != key {
					return true
				}
				used = true
				return false
			})
			if used {
				if _, ok := found[t]; !ok {
					found[t] = nextMd
				}
			}
			return true
		})
	}
	for t, md := range found {
		addGroup(t.name, "iterator", t.name, md.from.rel, md.line, []string{t.name})
	}
}

func (sg *signFinder) resolveFuncValue(e ast.Expr, from *source) string {
	e = unwrapParen(e)
	switch t := e.(type) {
	case *ast.Ident:
		if fn := sg.funcsByDir[from.dir+"\x00"+t.Name]; fn != nil {
			return fn.name
		}
	case *ast.SelectorExpr:
		id, ok := t.X.(*ast.Ident)
		if !ok {
			return ""
		}
		p, ok := from.imports[id.Name]
		if !ok {
			return ""
		}
		dir, local := sg.s.localDir(p)
		if !local {
			return ""
		}
		if fn := sg.funcsByDir[dir+"\x00"+t.Sel.Name]; fn != nil {
			return fn.name
		}
	}
	return ""
}

type tableInfo struct {
	name  string
	vi    *varInfo
	parts []string
}

func (sg *signFinder) resolveTable(e ast.Expr, from *source, tables map[string]*tableInfo) *tableInfo {
	e = unwrapParen(e)
	switch t := e.(type) {
	case *ast.Ident:
		vi := sg.lookupVar(from, t.Name)
		if vi == nil {
			return nil
		}
		return tables[vi.from.module+"."+vi.name]
	case *ast.SelectorExpr:
		id, ok := t.X.(*ast.Ident)
		if !ok {
			return nil
		}
		p, ok := from.imports[id.Name]
		if !ok {
			return nil
		}
		dir, local := sg.s.localDir(p)
		if !local {
			return nil
		}
		vi := sg.vars[dir+"\x00"+t.Sel.Name]
		if vi == nil {
			return nil
		}
		return tables[vi.from.module+"."+vi.name]
	}
	return nil
}

func isConstantKey(e ast.Expr) bool {
	e = unwrapParen(e)
	if _, ok := e.(*ast.BasicLit); ok {
		return true
	}
	if id, ok := e.(*ast.Ident); ok {
		return id.Name == "true" || id.Name == "false" || id.Name == "nil"
	}
	return false
}

func (sg *signFinder) strategies() {
	tables := map[string]*tableInfo{}
	for _, vi := range sg.varList {
		cl, ok := unwrapParen(vi.value).(*ast.CompositeLit)
		if !ok {
			continue
		}
		typ := cl.Type
		if typ == nil {
			typ = vi.typ
		}
		if typ == nil {
			continue
		}
		var values []ast.Expr
		switch unwrapParen(typ).(type) {
		case *ast.MapType:
			for _, elt := range cl.Elts {
				kv, ok := elt.(*ast.KeyValueExpr)
				if !ok {
					values = nil
					break
				}
				values = append(values, kv.Value)
			}
		case *ast.ArrayType:
			values = append(values, cl.Elts...)
		default:
			continue
		}
		if len(values) == 0 {
			continue
		}
		valid := true
		var parts []string
		for _, one := range values {
			if _, ok := unwrapParen(one).(*ast.FuncLit); ok {
				continue
			}
			name := sg.resolveFuncValue(one, vi.from)
			if name == "" {
				valid = false
				break
			}
			parts = append(parts, name)
		}
		if !valid {
			continue
		}
		parts = uniqueSorted(parts)
		if len(parts) < 3 {
			continue
		}
		tables[vi.from.module+"."+vi.name] = &tableInfo{name: vi.from.module + "." + vi.name, vi: vi, parts: parts}
	}
	type site struct {
		from *source
		line int
	}
	first := map[*tableInfo]*site{}
	record := func(t *tableInfo, from *source, line int) {
		if t == nil {
			return
		}
		if _, ok := first[t]; !ok {
			first[t] = &site{from: from, line: line}
		}
	}
	for _, b := range sg.bodies {
		if b.decl.Body == nil {
			continue
		}
		aliases := map[string]*tableInfo{}
		ast.Inspect(b.decl.Body, func(n ast.Node) bool {
			switch x := n.(type) {
			case *ast.AssignStmt:
				if len(x.Lhs) == len(x.Rhs) {
					for i, lhs := range x.Lhs {
						id, ok := lhs.(*ast.Ident)
						if !ok {
							continue
						}
						var t *tableInfo
						if idx, ok := unwrapParen(x.Rhs[i]).(*ast.IndexExpr); ok && !isConstantKey(idx.Index) {
							t = sg.resolveTable(idx.X, b.from, tables)
						}
						if t != nil {
							aliases[id.Name] = t
						} else {
							delete(aliases, id.Name)
						}
					}
				} else if len(x.Rhs) == 1 && len(x.Lhs) > 0 {
					if id, ok := x.Lhs[0].(*ast.Ident); ok {
						var t *tableInfo
						if idx, ok := unwrapParen(x.Rhs[0]).(*ast.IndexExpr); ok && !isConstantKey(idx.Index) {
							t = sg.resolveTable(idx.X, b.from, tables)
						}
						if t != nil {
							aliases[id.Name] = t
						} else {
							delete(aliases, id.Name)
						}
					}
				}
			case *ast.ValueSpec:
				for i, name := range x.Names {
					var t *tableInfo
					if len(x.Values) == len(x.Names) {
						if idx, ok := unwrapParen(x.Values[i]).(*ast.IndexExpr); ok && !isConstantKey(idx.Index) {
							t = sg.resolveTable(idx.X, b.from, tables)
						}
					} else if len(x.Values) == 1 && len(x.Names) > 1 && i == 0 {
						if idx, ok := unwrapParen(x.Values[0]).(*ast.IndexExpr); ok && !isConstantKey(idx.Index) {
							t = sg.resolveTable(idx.X, b.from, tables)
						}
					}
					if t != nil {
						aliases[name.Name] = t
					} else {
						delete(aliases, name.Name)
					}
				}
			case *ast.CallExpr:
				if idx, ok := unwrapParen(x.Fun).(*ast.IndexExpr); ok {
					if !isConstantKey(idx.Index) {
						record(sg.resolveTable(idx.X, b.from, tables), b.from, sg.s.line(x.Pos()))
					}
				} else if id, ok := unwrapParen(x.Fun).(*ast.Ident); ok {
					record(aliases[id.Name], b.from, sg.s.line(x.Pos()))
				}
			}
			return true
		})
	}
	for t, at := range first {
		rec := sg.s.records[at.from.module]
		if rec == nil {
			continue
		}
		addGroup(rec.Name, "strategy", t.name, at.from.rel, at.line, t.parts)
	}
}

func (sg *signFinder) calleeName(call *ast.CallExpr, from *source, env map[string]*typeInfo) string {
	switch f := unwrapParen(call.Fun).(type) {
	case *ast.Ident:
		if fn := sg.funcsByDir[from.dir+"\x00"+f.Name]; fn != nil {
			return fn.name
		}
	case *ast.SelectorExpr:
		if id, ok := f.X.(*ast.Ident); ok {
			if _, local := env[id.Name]; local {
				if base := env[id.Name]; base != nil {
					if md := sg.methodByName(base, f.Sel.Name); md != nil {
						return sg.methodFullName(md)
					}
				}
			} else if p, ok := from.imports[id.Name]; ok {
				if dir, local := sg.s.localDir(p); local {
					if fn := sg.funcsByDir[dir+"\x00"+f.Sel.Name]; fn != nil {
						return fn.name
					}
				}
				return ""
			}
		}
		if base := sg.inferType(f.X, env, from); base != nil {
			if md := sg.methodByName(base, f.Sel.Name); md != nil {
				return sg.methodFullName(md)
			}
		}
	}
	return ""
}

func (sg *signFinder) endsFlow(list []ast.Stmt) bool {
	if len(list) == 0 {
		return false
	}
	last := list[len(list)-1]
	switch last.(type) {
	case *ast.ReturnStmt, *ast.BranchStmt:
		return true
	}
	return sg.isRaise(last)
}

func (sg *signFinder) pipes() {
	for _, b := range sg.bodies {
		if b.decl.Body == nil {
			continue
		}
		env := sg.envOf(b)
		kept := map[string][]string{}
		var through func(ast.Expr, string) []string
		through = func(e ast.Expr, name string) []string {
			call, ok := unwrapParen(e).(*ast.CallExpr)
			if !ok {
				return nil
			}
			var inner []string
			hasName := false
			for _, arg := range call.Args {
				if id, ok := unwrapParen(arg).(*ast.Ident); ok && id.Name == name {
					hasName = true
				}
				if c, ok := unwrapParen(arg).(*ast.CallExpr); ok && len(inner) == 0 {
					if ch := through(c, name); len(ch) > 0 {
						inner = ch
					}
				}
			}
			callee := sg.calleeName(call, b.from, env)
			if callee == "" {
				return nil
			}
			if !hasName && len(inner) == 0 {
				return nil
			}
			return append(inner, callee)
		}
		var read func([]ast.Stmt)
		read = func(stmts []ast.Stmt) {
			for _, step := range stmts {
				switch x := step.(type) {
				case *ast.IfStmt:
					if x.Else == nil && !sg.endsFlow(x.Body.List) {
						read(x.Body.List)
					}
				case *ast.AssignStmt:
					if len(x.Lhs) == len(x.Rhs) {
						for i, lhs := range x.Lhs {
							if id, ok := lhs.(*ast.Ident); ok {
								kept[id.Name] = append(kept[id.Name], through(x.Rhs[i], id.Name)...)
							}
						}
					} else if len(x.Rhs) == 1 {
						for _, lhs := range x.Lhs {
							if id, ok := lhs.(*ast.Ident); ok {
								kept[id.Name] = append(kept[id.Name], through(x.Rhs[0], id.Name)...)
							}
						}
					}
				}
			}
		}
		read(b.decl.Body.List)
		for _, steps := range kept {
			if len(uniqueSorted(steps)) < 2 {
				continue
			}
			all := uniqueSorted(steps)
			var parts []string
			for _, one := range all {
				if one != b.fullName {
					parts = append(parts, one)
				}
			}
			if len(parts) < 3 {
				continue
			}
			addGroup(sg.bodyRecordName(b), "pipes_and_filters", b.fullName, b.from.rel, b.line, parts)
		}
	}
	sg.channelPipes()
}

func (sg *signFinder) isStage(b *bodyRef) bool {
	if b.decl.Body == nil {
		return false
	}
	if countFields(b.decl.Type.Params) != 1 || countFields(b.decl.Type.Results) != 1 {
		return false
	}
	p, ok := unwrapParen(b.decl.Type.Params.List[0].Type).(*ast.ChanType)
	if !ok {
		return false
	}
	r, ok := unwrapParen(b.decl.Type.Results.List[0].Type).(*ast.ChanType)
	if !ok {
		return false
	}
	return sg.s.typeText(p.Value, b.from) == sg.s.typeText(r.Value, b.from)
}

func cloneChains(in map[string][]string) map[string][]string {
	out := make(map[string][]string, len(in))
	for k, v := range in {
		out[k] = append([]string{}, v...)
	}
	return out
}

func contains(one []string, name string) bool {
	for _, s := range one {
		if s == name {
			return true
		}
	}
	return false
}

func (sg *signFinder) channelChain(b *bodyRef, stages map[string]bool, strict bool) []string {
	typeEnv := sg.envOf(b)
	chEnv := map[string][]string{}
	if b.decl.Type.Params != nil {
		for _, p := range b.decl.Type.Params.List {
			if _, ok := unwrapParen(p.Type).(*ast.ChanType); !ok {
				continue
			}
			for _, n := range p.Names {
				chEnv[n.Name] = nil
			}
		}
	}
	best := []string{}
	consider := func(chain []string) {
		if len(uniqueSorted(chain)) > len(uniqueSorted(best)) {
			best = append([]string{}, chain...)
		}
	}
	var chainFrom func(ast.Expr, map[string][]string) ([]string, bool)
	chainFrom = func(e ast.Expr, env map[string][]string) ([]string, bool) {
		e = unwrapParen(e)
		switch x := e.(type) {
		case *ast.Ident:
			if c, ok := env[x.Name]; ok {
				return append([]string{}, c...), true
			}
		case *ast.CallExpr:
			callee := sg.calleeName(x, b.from, typeEnv)
			if callee == "" || !stages[callee] {
				return nil, false
			}
			var argChain []string
			found := false
			for _, arg := range x.Args {
				if c, ok := chainFrom(arg, env); ok {
					argChain = c
					found = true
					break
				}
			}
			if strict && !found {
				return nil, false
			}
			if contains(argChain, callee) {
				return argChain, true
			}
			return append(argChain, callee), true
		}
		return nil, false
	}
	var walk func([]ast.Stmt, map[string][]string)
	walk = func(stmts []ast.Stmt, env map[string][]string) {
		for _, st := range stmts {
			switch x := st.(type) {
			case *ast.AssignStmt:
				if len(x.Lhs) == len(x.Rhs) {
					for i, lhs := range x.Lhs {
						id, ok := lhs.(*ast.Ident)
						if !ok {
							continue
						}
						if c, ok := chainFrom(x.Rhs[i], env); ok {
							env[id.Name] = c
							consider(c)
						} else if rid, ok := unwrapParen(x.Rhs[i]).(*ast.Ident); ok {
							if c, ok := env[rid.Name]; ok {
								env[id.Name] = append([]string{}, c...)
								consider(c)
							} else {
								delete(env, id.Name)
							}
						} else {
							delete(env, id.Name)
						}
					}
				} else if len(x.Rhs) == 1 && len(x.Lhs) > 0 {
					if id, ok := x.Lhs[0].(*ast.Ident); ok {
						if c, ok := chainFrom(x.Rhs[0], env); ok {
							env[id.Name] = c
							consider(c)
						} else {
							delete(env, id.Name)
						}
					}
				}
			case *ast.DeclStmt:
				gd, ok := x.Decl.(*ast.GenDecl)
				if !ok {
					continue
				}
				for _, spec := range gd.Specs {
					vs, ok := spec.(*ast.ValueSpec)
					if !ok {
						continue
					}
					for i, n := range vs.Names {
						if len(vs.Values) == len(vs.Names) {
							if c, ok := chainFrom(vs.Values[i], env); ok {
								env[n.Name] = c
								consider(c)
							} else {
								delete(env, n.Name)
							}
						} else if len(vs.Values) == 1 && len(vs.Names) > 1 && i == 0 {
							if c, ok := chainFrom(vs.Values[0], env); ok {
								env[n.Name] = c
								consider(c)
							} else {
								delete(env, n.Name)
							}
						} else if vs.Type != nil {
							if _, ok := unwrapParen(vs.Type).(*ast.ChanType); ok {
								env[n.Name] = nil
							}
						}
					}
				}
			case *ast.ExprStmt:
				if call, ok := x.X.(*ast.CallExpr); ok {
					if c, ok := chainFrom(call, env); ok {
						consider(c)
					}
				}
			case *ast.ReturnStmt:
				for _, res := range x.Results {
					if c, ok := chainFrom(res, env); ok {
						consider(c)
					}
				}
			case *ast.IfStmt:
				if x.Init != nil {
					walk([]ast.Stmt{x.Init}, env)
				}
				walk(x.Body.List, cloneChains(env))
				if x.Else != nil {
					switch e := x.Else.(type) {
					case *ast.BlockStmt:
						walk(e.List, cloneChains(env))
					case *ast.IfStmt:
						walk([]ast.Stmt{e}, cloneChains(env))
					}
				}
			case *ast.ForStmt:
				if x.Init != nil {
					walk([]ast.Stmt{x.Init}, env)
				}
				walk(x.Body.List, cloneChains(env))
			case *ast.RangeStmt:
				walk(x.Body.List, cloneChains(env))
			case *ast.BlockStmt:
				walk(x.List, cloneChains(env))
			case *ast.SwitchStmt:
				if x.Body != nil {
					for _, c := range x.Body.List {
						if cc, ok := c.(*ast.CaseClause); ok {
							walk(cc.Body, cloneChains(env))
						}
					}
				}
			case *ast.TypeSwitchStmt:
				if x.Body != nil {
					for _, c := range x.Body.List {
						if cc, ok := c.(*ast.CaseClause); ok {
							walk(cc.Body, cloneChains(env))
						}
					}
				}
			case *ast.SelectStmt:
				if x.Body != nil {
					for _, c := range x.Body.List {
						if cc, ok := c.(*ast.CommClause); ok {
							walk(cc.Body, cloneChains(env))
						}
					}
				}
			case *ast.GoStmt:
				if c, ok := chainFrom(x.Call, env); ok {
					consider(c)
				}
			case *ast.DeferStmt:
				if c, ok := chainFrom(x.Call, env); ok {
					consider(c)
				}
			case *ast.LabeledStmt:
				walk([]ast.Stmt{x.Stmt}, env)
			}
		}
	}
	walk(b.decl.Body.List, chEnv)
	return best
}

func (sg *signFinder) channelPipes() {
	stages := map[string]bool{}
	stageBodies := map[string]*bodyRef{}
	for _, b := range sg.bodies {
		if sg.isStage(b) {
			stages[b.fullName] = true
			stageBodies[b.fullName] = b
		}
	}
	if len(stages) < 3 {
		return
	}
	memo := map[string][]string{}
	visiting := map[string]bool{}
	var stageChain func(string) []string
	stageChain = func(name string) []string {
		if c, ok := memo[name]; ok {
			return c
		}
		if visiting[name] {
			return []string{name}
		}
		visiting[name] = true
		b := stageBodies[name]
		body := sg.channelChain(b, stages, true)
		chain := append([]string{name}, body...)
		if len(body) > 0 {
			last := body[len(body)-1]
			if _, ok := stageBodies[last]; ok && !visiting[last] {
				down := stageChain(last)
				if len(down) > 1 {
					chain = append(chain, down[1:]...)
				}
			}
		}
		visiting[name] = false
		chain = dedupe(chain)
		memo[name] = chain
		return chain
	}
	for name, b := range stageBodies {
		chain := dedupe(stageChain(name))
		if len(chain) < 3 {
			continue
		}
		addGroup(sg.bodyRecordName(b), "pipes_and_filters", name, b.from.rel, b.line, chain)
	}
	for _, b := range sg.bodies {
		if _, ok := stageBodies[b.fullName]; ok {
			continue
		}
		chain := dedupe(sg.channelChain(b, stages, false))
		if len(chain) < 3 {
			continue
		}
		addGroup(sg.bodyRecordName(b), "pipes_and_filters", b.fullName, b.from.rel, b.line, chain)
	}
}

func (sg *signFinder) isStruct(t *typeInfo) bool {
	if t == nil {
		return false
	}
	_, ok := t.spec.Type.(*ast.StructType)
	return ok
}

func (sg *signFinder) visitors() {
	found := map[*typeInfo]bool{}
	for _, b := range sg.bodies {
		if b.decl.Body == nil || b.recvType == nil || b.recvName == "" || !sg.isStruct(b.recvType) {
			continue
		}
		params := map[string]bool{}
		if b.decl.Type.Params != nil {
			for _, p := range b.decl.Type.Params.List {
				for _, n := range p.Names {
					params[n.Name] = true
				}
			}
		}
		if len(params) == 0 {
			continue
		}
		ast.Inspect(b.decl.Body, func(n ast.Node) bool {
			call, ok := n.(*ast.CallExpr)
			if !ok || len(call.Args) == 0 {
				return true
			}
			sel, ok := call.Fun.(*ast.SelectorExpr)
			if !ok {
				return true
			}
			name := sel.Sel.Name
			if !(strings.HasPrefix(name, "Visit") || strings.HasPrefix(name, "visit")) || len(name) < 5 {
				return true
			}
			id, ok := sel.X.(*ast.Ident)
			if !ok || !params[id.Name] {
				return true
			}
			arg := unwrapParen(call.Args[0])
			if un, ok := arg.(*ast.UnaryExpr); ok && un.Op == token.AND {
				arg = unwrapParen(un.X)
			}
			self, ok := arg.(*ast.Ident)
			if !ok || self.Name != b.recvName {
				return true
			}
			if !found[b.recvType] {
				found[b.recvType] = true
				addGroup(b.recvType.name, "visitor", b.recvType.name, b.from.rel, sg.s.line(call.Pos()), []string{b.recvType.name})
			}
			return false
		})
	}
}

func (sg *signFinder) states() {
	for _, it := range sg.ifaces {
		var impls []*typeInfo
		implSet := map[*typeInfo]bool{}
		for _, t := range sg.structs {
			r := sg.s.records[t.name]
			if r == nil {
				continue
			}
			for _, one := range r.Impl {
				if one == it.name {
					impls = append(impls, t)
					implSet[t] = true
					break
				}
			}
		}
		if len(impls) < 3 {
			continue
		}
		type ctxField struct {
			ctx   *typeInfo
			field string
		}
		var contexts []ctxField
		for _, c := range sg.structs {
			for _, f := range sg.fields[c] {
				if f.direct == it {
					contexts = append(contexts, ctxField{ctx: c, field: f.name})
				}
			}
		}
		if len(contexts) == 0 {
			continue
		}
		for _, cf := range contexts {
			setters := map[*typeInfo]bool{}
			assigned := map[*typeInfo]bool{}
			var firstFrom *source
			firstLine := 0
			for _, b := range sg.bodies {
				if b.decl.Body == nil || b.recvType == nil || !implSet[b.recvType] {
					continue
				}
				env := sg.envOf(b)
				ast.Inspect(b.decl.Body, func(n ast.Node) bool {
					a, ok := n.(*ast.AssignStmt)
					if !ok || len(a.Lhs) != len(a.Rhs) {
						return true
					}
					for i, lhs := range a.Lhs {
						sel, ok := lhs.(*ast.SelectorExpr)
						if !ok || sel.Sel.Name != cf.field {
							continue
						}
						if sg.inferType(sel.X, env, b.from) != cf.ctx {
							continue
						}
						val := sg.inferType(a.Rhs[i], env, b.from)
						if val == nil || !implSet[val] {
							continue
						}
						setters[b.recvType] = true
						assigned[val] = true
						if firstLine == 0 {
							firstFrom = b.from
							firstLine = sg.s.line(a.Pos())
						}
					}
					return true
				})
			}
			if len(setters) < 3 || len(assigned) < 2 {
				continue
			}
			parts := make([]string, 0, len(impls))
			for _, t := range impls {
				parts = append(parts, t.name)
			}
			rec := sg.s.records[cf.ctx.name]
			if rec == nil {
				rec = sg.s.records[it.name]
			}
			if rec == nil {
				continue
			}
			addGroup(rec.Name, "state", it.name, firstFrom.rel, firstLine, parts)
		}
	}
}

// --- the helpers the signs of the own files share, they stand here once ---

// the kinds a type of a field, a parameter or an answer can be.
const (
	kindPlain     = iota // a basic type, an error, a date, an identifier: data, not a thing
	kindObject           // a struct, here or in a library, or a pointer to one
	kindInterface        // an interface with methods
	kindFunc             // a function type, named or plain
	kindContainer        // a slice, an array, a map, a channel
	kindUnknown          // the empty interface, or a type the reader does not see
)

var basicNames = map[string]bool{"string": true, "bool": true, "byte": true, "rune": true, "error": true,
	"int": true, "int8": true, "int16": true, "int32": true, "int64": true, "uint": true, "uint8": true,
	"uint16": true, "uint32": true, "uint64": true, "uintptr": true, "float32": true, "float64": true,
	"complex64": true, "complex128": true, "any": true}

// carrierPaths are the imports whose named types are a value the class only carries, not an object it adapts.
var carrierPaths = map[string]bool{"time": true, "errors": true, "context": true, "io": true, "io/fs": true,
	"io/ioutil": true, "os": true, "log": true, "log/slog": true, "bytes": true, "strings": true, "sync": true,
	"sync/atomic": true, "math/big": true, "regexp": true}

func isCarrierPath(p string) bool {
	return carrierPaths[p] || strings.HasPrefix(p, "net/") || strings.HasSuffix(p, "/time") || strings.HasSuffix(p, "/errors") ||
		strings.Contains(p, "/log/") || strings.Contains(p, "/uuid") || strings.HasSuffix(p, "/log") ||
		strings.HasSuffix(p, "/logger") || strings.Contains(p, "/zap") || strings.Contains(p, "/logrus") ||
		strings.Contains(p, "/zerolog")
}

// kindOf says what the type of an expression is: an object, an interface, a function, data or a container.
func (sg *signFinder) kindOf(e ast.Expr, from *source, depth int) int {
	e = unwrapParen(e)
	if star, ok := e.(*ast.StarExpr); ok {
		e = unwrapParen(star.X)
	}
	switch t := e.(type) {
	case *ast.ArrayType, *ast.MapType, *ast.ChanType, *ast.Ellipsis:
		return kindContainer
	case *ast.FuncType:
		return kindFunc
	case *ast.InterfaceType:
		for _, m := range t.Methods.List {
			if _, ok := m.Type.(*ast.FuncType); ok {
				return kindInterface
			}
		}
		return kindUnknown // interface{} and any carry anything
	case *ast.IndexExpr:
		return sg.kindOf(t.X, from, depth)
	case *ast.IndexListExpr:
		return sg.kindOf(t.X, from, depth)
	case *ast.Ident:
		if basicNames[t.Name] {
			if t.Name == "any" {
				return kindUnknown
			}
			return kindPlain
		}
		if depth > 4 {
			return kindUnknown
		}
		if one := sg.s.typeOf(t.Name, from); one != nil {
			return sg.kindOfSpec(one, depth+1)
		}
		return kindUnknown
	case *ast.SelectorExpr:
		id, ok := t.X.(*ast.Ident)
		if !ok {
			return kindUnknown
		}
		p, known := from.imports[id.Name]
		if !known {
			return kindUnknown
		}
		if dir, local := sg.s.localDir(p); local {
			if one := sg.s.types[dir+"\x00"+t.Sel.Name]; one != nil {
				return sg.kindOfSpec(one, depth+1)
			}
			return kindUnknown
		}
		if isCarrierPath(p) {
			return kindPlain
		}
		return kindObject
	}
	return kindUnknown
}

func (sg *signFinder) kindOfSpec(one *typeInfo, depth int) int {
	if depth > 4 {
		return kindUnknown
	}
	switch t := one.spec.Type.(type) {
	case *ast.StructType:
		return kindObject
	case *ast.InterfaceType:
		return sg.kindOf(t, one.from, depth+1)
	case *ast.FuncType:
		return kindFunc
	}
	return sg.kindOf(one.spec.Type, one.from, depth+1)
}

// paramsOf names the parameters of a function or method.
func paramsOf(decl *ast.FuncDecl) map[string]bool {
	out := map[string]bool{}
	if decl.Type.Params == nil {
		return out
	}
	for _, p := range decl.Type.Params.List {
		for _, n := range p.Names {
			out[n.Name] = true
		}
	}
	return out
}

func (sg *signFinder) isPointerRecv(md *methodInfo) bool {
	if md.decl.Recv == nil || len(md.decl.Recv.List) == 0 {
		return false
	}
	_, ok := unwrapParen(md.decl.Recv.List[0].Type).(*ast.StarExpr)
	return ok
}

// heldKey names the type of one kept thing: the innermost element behind slices, maps and pointers.
func (sg *signFinder) heldKey(e ast.Expr, from *source) string {
	for {
		e = unwrapParen(e)
		if elt, ok := sliceOf(e); ok {
			e = elt
			continue
		}
		if _, val, ok := mapOf(e); ok {
			e = val
			continue
		}
		if star, ok := e.(*ast.StarExpr); ok {
			e = unwrapParen(star.X)
			continue
		}
		break
	}
	if one := sg.typeInfoOf(e, from); one != nil {
		return one.name
	}
	return sg.exprText(e)
}

// mapOf gives the key and value types of a map field.
func mapOf(e ast.Expr) (key, val ast.Expr, ok bool) {
	m, ok := unwrapParen(e).(*ast.MapType)
	if !ok {
		return nil, nil, false
	}
	return m.Key, m.Value, true
}

// sliceOf gives the element type of a slice field.
func sliceOf(e ast.Expr) (elt ast.Expr, ok bool) {
	a, is := unwrapParen(e).(*ast.ArrayType)
	if !is || a.Len != nil {
		return nil, false
	}
	return a.Elt, true
}

// funcResults lists the types a function gives back.
func funcResults(decl *ast.FuncDecl) []ast.Expr {
	var out []ast.Expr
	if decl.Type.Results == nil {
		return out
	}
	for _, r := range decl.Type.Results.List {
		n := len(r.Names)
		if n == 0 {
			n = 1
		}
		for i := 0; i < n; i++ {
			out = append(out, r.Type)
		}
	}
	return out
}

// belowTypes names the structs of this project that answer an interface.
func (sg *signFinder) belowTypes(iface *typeInfo) []string {
	var out []string
	for _, t := range sg.structs {
		r := sg.s.records[t.name]
		if r == nil {
			continue
		}
		for _, one := range r.Impl {
			if one == iface.name {
				out = append(out, t.name)
				break
			}
		}
	}
	sort.Strings(out)
	return out
}

// isNilCheck asks whether an expression tests a value against nil.
func isNilCheck(b *ast.BinaryExpr) (ast.Expr, bool) {
	if b.Op != token.EQL && b.Op != token.NEQ {
		return nil, false
	}
	if isNil(b.Y) {
		return b.X, true
	}
	if isNil(b.X) {
		return b.Y, true
	}
	return nil, false
}

func (sg *signFinder) stateFunctions() {
	for _, t := range sg.s.types {
		ft, ok := t.spec.Type.(*ast.FuncType)
		if !ok {
			continue
		}
		if countFields(ft.Params) != 1 || countFields(ft.Results) != 1 {
			continue
		}
		ptr, ok := unwrapParen(ft.Params.List[0].Type).(*ast.StarExpr)
		if !ok {
			continue
		}
		context := sg.typeInfoOf(ptr.X, t.from)
		if context == nil {
			continue
		}
		res, ok := unwrapParen(ft.Results.List[0].Type).(*ast.Ident)
		if !ok || res.Name != t.spec.Name.Name {
			continue
		}
		var fns []*bodyRef
		for _, b := range sg.bodies {
			if b.decl.Recv != nil || b.from.dir != t.from.dir {
				continue
			}
			if countFields(b.decl.Type.Params) != 1 || countFields(b.decl.Type.Results) != 1 {
				continue
			}
			p, ok := unwrapParen(b.decl.Type.Params.List[0].Type).(*ast.StarExpr)
			if !ok {
				continue
			}
			if sg.s.typeText(p.X, b.from) != sg.s.typeText(ptr.X, t.from) {
				continue
			}
			if sg.s.typeText(b.decl.Type.Results.List[0].Type, b.from) != sg.s.typeText(ft.Results.List[0].Type, t.from) {
				continue
			}
			fns = append(fns, b)
		}
		if len(fns) < 3 {
			continue
		}
		parts := make([]string, 0, len(fns))
		for _, b := range fns {
			parts = append(parts, b.fullName)
		}
		addGroup(t.name, "state", t.name, t.from.rel, sg.s.line(t.spec.Pos()), parts)
	}
}


// An active record is no domain model and no repository: its parts leave those groups.
func oneNamePerClass() {
	rows := map[string]bool{}
	for _, groups := range groupsByRecord {
		for _, g := range groups {
			if g.Kind == "active_record" {
				for _, part := range g.Parts {
					rows[part] = true
				}
			}
		}
	}
	if len(rows) == 0 {
		return
	}
	for name, groups := range groupsByRecord {
		kept := groups[:0]
		for _, g := range groups {
			if g.Kind == "domain_model" || g.Kind == "repository" {
				parts := make([]string, 0, len(g.Parts))
				for _, part := range g.Parts {
					if !rows[part] {
						parts = append(parts, part)
					}
				}
				if len(parts) < 3 {
					continue
				}
				g.Parts = parts
			}
			kept = append(kept, g)
		}
		groupsByRecord[name] = kept
	}
}
