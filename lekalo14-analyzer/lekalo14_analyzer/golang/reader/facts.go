// Signs of design patterns in Go: the shapes of one language, read from the facts.
package reader

import (
	"encoding/json"
	"go/ast"
	"go/printer"
	"go/token"
	"sort"
	"strings"
)

// group is one sign: what kind of pattern, where it shows, and which parts take part.
type Group struct {
	Kind  string   `json:"kind"`
	Name  string   `json:"name"`
	File  string   `json:"file"`
	Line  int      `json:"line"`
	Parts []string `json:"parts"`
}

// GroupsByRecord Holds the groups of every record by its full name while one scan runs.
var GroupsByRecord = map[string][]Group{}

// recordAlias hides the MarshalJSON of record from the embedded value.
type recordAlias Record

// MarshalJSON writes the facts of a record and, when there are any, its groups.
func (r Record) MarshalJSON() ([]byte, error) {
	return json.Marshal(struct {
		recordAlias
		Groups []Group `json:"groups,omitempty"`
	}{recordAlias(r), GroupsByRecord[r.Name]})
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

func UniqueSorted(one []string) []string {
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

func Dedupe(one []string) []string {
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

func AddGroup(record, kind, name, file string, line int, parts []string) {
	if record == "" {
		return
	}
	parts = UniqueSorted(parts)
	if len(parts) == 0 {
		return
	}
	one := Group{Kind: kind, Name: name, File: file, Line: line, Parts: parts}
	for _, old := range GroupsByRecord[record] {
		if old.Kind == one.Kind && old.Name == one.Name && sameStrings(old.Parts, one.Parts) {
			return
		}
	}
	GroupsByRecord[record] = append(GroupsByRecord[record], one)
}

func SortGroups() {
	for record, list := range GroupsByRecord {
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
		GroupsByRecord[record] = list
	}
}

type FieldInfo struct {
	Name     string
	Typ      ast.Expr
	From     *Source
	Info     *TypeInfo // the type itself, a pointer to it unwrapped
	Direct   *TypeInfo // only when the field has exactly that type, not a pointer or a slice
	Slice    bool
	Elem     *TypeInfo // the type inside a slice or an array
	Pointer  bool
	Embedded bool
}

type MethodInfo struct {
	Name       string
	Decl       *ast.FuncDecl
	From       *Source
	Line       int
	Recv       string
	Owner      *TypeInfo
	OwnerShort string
}

type FuncInfo struct {
	Name  string
	Short string
	Decl  *ast.FuncDecl
	From  *Source
	Line  int
}

type VarInfo struct {
	Name  string
	Typ   ast.Expr
	Value ast.Expr
	From  *Source
	Line  int
}

type BodyRef struct {
	Decl      *ast.FuncDecl
	From      *Source
	Line      int
	Short     string
	FullName  string
	RecvType  *TypeInfo
	RecvName  string
	RecvShort string
}

type Facts struct {
	S          *Scanner
	ByName     map[string]*TypeInfo
	Structs    []*TypeInfo
	Ifaces     []*TypeInfo
	Fields     map[*TypeInfo][]FieldInfo
	Methods    map[*TypeInfo][]MethodInfo
	Bodies     []*BodyRef
	FuncsByDir map[string]*FuncInfo
	Vars       map[string]*VarInfo
	VarList    []*VarInfo
}

func ResetGroups() {
	GroupsByRecord = map[string][]Group{}
}

func UnwrapParen(e ast.Expr) ast.Expr {
	for {
		p, ok := e.(*ast.ParenExpr)
		if !ok {
			return e
		}
		e = p.X
	}
}

func CountFields(f *ast.FieldList) int {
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

func FirstFieldName(f *ast.FieldList) string {
	if f == nil || len(f.List) == 0 {
		return ""
	}
	if len(f.List[0].Names) > 0 {
		return f.List[0].Names[0].Name
	}
	return ""
}

func (sg *Facts) TypeInfoOf(e ast.Expr, from *Source) *TypeInfo {
	e = UnwrapParen(e)
	for {
		switch t := e.(type) {
		case *ast.StarExpr:
			e = UnwrapParen(t.X)
		default:
			goto done
		}
	}
done:
	name := BaseName(e)
	if name == "" {
		return nil
	}
	return sg.S.TypeOf(name, from)
}

func (sg *Facts) Build() {
	for _, t := range sg.S.Types {
		sg.ByName[t.Name] = t
		switch st := t.Spec.Type.(type) {
		case *ast.StructType:
			sg.Structs = append(sg.Structs, t)
			for _, f := range st.Fields.List {
				names := f.Names
				embedded := len(names) == 0
				if embedded {
					names = []*ast.Ident{ast.NewIdent(BaseName(f.Type))}
				}
				for _, n := range names {
					if n == nil || n.Name == "" {
						continue
					}
					info := sg.TypeInfoOf(f.Type, t.From)
					fi := FieldInfo{Name: n.Name, Typ: f.Type, From: t.From, Info: info, Embedded: embedded}
					switch ft := UnwrapParen(f.Type).(type) {
					case *ast.StarExpr:
						fi.Pointer = true
					case *ast.ArrayType:
						if ft.Len == nil {
							fi.Slice = true
						}
						fi.Elem = sg.TypeInfoOf(ft.Elt, t.From)
					default:
						fi.Direct = info
					}
					sg.Fields[t] = append(sg.Fields[t], fi)
				}
			}
		case *ast.InterfaceType:
			sg.Ifaces = append(sg.Ifaces, t)
		}
	}
	sort.Slice(sg.Structs, func(i, j int) bool { return sg.Structs[i].Name < sg.Structs[j].Name })
	for _, from := range sg.S.Sources {
		for _, d := range from.Tree.Decls {
			switch one := d.(type) {
			case *ast.FuncDecl:
				if one.Recv == nil {
					fi := &FuncInfo{Name: from.Module + "." + one.Name.Name, Short: one.Name.Name, Decl: one, From: from, Line: sg.S.Line(one.Pos())}
					sg.FuncsByDir[from.Dir+"\x00"+one.Name.Name] = fi
					sg.Bodies = append(sg.Bodies, &BodyRef{Decl: one, From: from, Line: fi.Line, Short: fi.Short, FullName: fi.Name})
					continue
				}
				recvShort := BaseName(one.Recv.List[0].Type)
				owner := sg.S.TypeOf(recvShort, from)
				recvName := ""
				if len(one.Recv.List[0].Names) > 0 {
					recvName = one.Recv.List[0].Names[0].Name
				}
				md := MethodInfo{Name: one.Name.Name, Decl: one, From: from, Line: sg.S.Line(one.Pos()), Recv: recvName, Owner: owner, OwnerShort: recvShort}
				if owner != nil {
					sg.Methods[owner] = append(sg.Methods[owner], md)
				}
				full := from.Module + "." + recvShort + "." + one.Name.Name
				sg.Bodies = append(sg.Bodies, &BodyRef{Decl: one, From: from, Line: md.Line, Short: one.Name.Name, FullName: full, RecvType: owner, RecvName: recvName, RecvShort: recvShort})
			case *ast.GenDecl:
				if one.Tok != token.VAR {
					continue
				}
				for _, spec := range one.Specs {
					vs := spec.(*ast.ValueSpec)
					for i, n := range vs.Names {
						vi := &VarInfo{Name: n.Name, Typ: vs.Type, From: from, Line: sg.S.Line(n.Pos())}
						if len(vs.Values) == len(vs.Names) {
							vi.Value = vs.Values[i]
						}
						sg.Vars[from.Dir+"\x00"+vi.Name] = vi
						sg.VarList = append(sg.VarList, vi)
					}
				}
			}
		}
	}
	sort.Slice(sg.Bodies, func(i, j int) bool {
		if sg.Bodies[i].From.Rel != sg.Bodies[j].From.Rel {
			return sg.Bodies[i].From.Rel < sg.Bodies[j].From.Rel
		}
		return sg.Bodies[i].Line < sg.Bodies[j].Line
	})
}

func (sg *Facts) LookupVar(from *Source, name string) *VarInfo {
	return sg.Vars[from.Dir+"\x00"+name]
}

func (sg *Facts) MethodByName(t *TypeInfo, name string) *MethodInfo {
	if t == nil {
		return nil
	}
	for i := range sg.Methods[t] {
		if sg.Methods[t][i].Name == name {
			return &sg.Methods[t][i]
		}
	}
	for _, f := range sg.Fields[t] {
		if f.Embedded && f.Info != nil {
			if md := sg.MethodByName(f.Info, name); md != nil {
				return md
			}
		}
	}
	return nil
}

func (sg *Facts) MethodFullName(md *MethodInfo) string {
	return md.From.Module + "." + md.OwnerShort + "." + md.Name
}

func (sg *Facts) IfaceMethods(t *TypeInfo) map[string]bool {
	all, _ := sg.S.AllMethods(t, map[*TypeInfo]bool{})
	out := map[string]bool{}
	for n := range all {
		out[n] = true
	}
	return out
}

func (sg *Facts) IsRaise(st ast.Stmt) bool {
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

func (sg *Facts) IsPlain(e ast.Expr) bool {
	e = UnwrapParen(e)
	if _, ok := e.(*ast.BasicLit); ok {
		return true
	}
	id, ok := e.(*ast.Ident)
	return ok && (id.Name == "nil" || id.Name == "true" || id.Name == "false")
}

func (sg *Facts) Holds(nodes []ast.Node, target *ast.CallExpr) bool {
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

func (sg *Facts) Passes(nodes []ast.Node, method string) bool {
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

func StmtNodes(list []ast.Stmt) []ast.Node {
	out := make([]ast.Node, len(list))
	for i, one := range list {
		out[i] = one
	}
	return out
}

func (sg *Facts) IsKept(e ast.Expr, recv string) bool {
	e = UnwrapParen(e)
	for {
		switch t := e.(type) {
		case *ast.IndexExpr:
			e = UnwrapParen(t.X)
		case *ast.IndexListExpr:
			e = UnwrapParen(t.X)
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

func (sg *Facts) IfRest(ifs *ast.IfStmt, steps []ast.Stmt, i int) []ast.Node {
	if ifs.Else != nil {
		switch e := ifs.Else.(type) {
		case *ast.BlockStmt:
			if len(e.List) > 0 {
				return StmtNodes(e.List)
			}
		case *ast.IfStmt:
			return []ast.Node{e}
		}
	}
	if i+1 < len(steps) {
		return StmtNodes(steps[i+1:])
	}
	return nil
}

// WrapBehavior says how a wrapper treats the call it forwards.
type WrapBehavior int

const (
	WrapPasses WrapBehavior = iota
	WrapRefuses
	WrapDecides
)

// WayOf says how a wrapper method treats the call it forwards, as in the Python signs.
func (sg *Facts) WayOf(steps []ast.Stmt, call *ast.CallExpr, recv, method string) WrapBehavior {
	for i, step := range steps {
		if ifs, ok := step.(*ast.IfStmt); ok && sg.Holds(StmtNodes(ifs.Body.List), call) {
			keeps := false
			ast.Inspect(ifs.Body, func(x ast.Node) bool {
				if a, ok := x.(*ast.AssignStmt); ok && len(a.Lhs) > 0 && len(a.Rhs) > 0 {
					for _, lhs := range a.Lhs {
						if sg.IsKept(lhs, recv) && sg.Holds([]ast.Node{a.Rhs[0]}, call) {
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
			rest := sg.IfRest(ifs, steps, i)
			if keeps || alone {
				return WrapRefuses
			}
			if sg.Passes(rest, method) {
				return WrapPasses
			}
			return WrapDecides
		}
		if sg.Holds([]ast.Node{step}, call) {
			return WrapPasses
		}
		var last ast.Stmt
		if ifs, ok := step.(*ast.IfStmt); ok && !sg.Passes([]ast.Node{ifs}, method) {
			if n := len(ifs.Body.List); n > 0 {
				last = ifs.Body.List[n-1]
			}
		}
		if last != nil {
			if sg.IsRaise(last) {
				return WrapRefuses
			}
			if ret, ok := last.(*ast.ReturnStmt); ok {
				if len(ret.Results) == 0 {
					return WrapRefuses
				}
				lastVal := ret.Results[len(ret.Results)-1]
				if sg.IsPlain(lastVal) || sg.IsKept(lastVal, recv) {
					return WrapRefuses
				}
				return WrapDecides
			}
		}
	}
	return WrapPasses
}

// WrapRow is one wrapper of a contract: its shape and the way it treats the forwarded call.
type WrapRow struct {
	Behavior   WrapBehavior
	Iface      *TypeInfo
	StructType *TypeInfo
	File       string
	Line       int
}

// WrapRows lists the wrappers of every contract of the project.
func (sg *Facts) WrapRows() []WrapRow {
	type key struct {
		st    *TypeInfo
		iface *TypeInfo
	}
	per := map[key]WrapRow{}
	for _, t := range sg.Structs {
		r := sg.S.Records[t.Name]
		if r == nil {
			continue
		}
		for _, ifaceName := range r.Impl {
			it := sg.ByName[ifaceName]
			if it == nil || !IsInterface(it) {
				continue
			}
			fieldNames := map[string]bool{}
			for _, f := range sg.Fields[t] {
				if f.Direct == it {
					fieldNames[f.Name] = true
				}
			}
			if len(fieldNames) == 0 {
				continue
			}
			ways := map[WrapBehavior]bool{}
			same := map[string]bool{}
			held := map[string]bool{}
			var firstFile string
			firstLine := 0
			for _, md := range sg.Methods[t] {
				if md.Decl.Body == nil || md.Recv == "" {
					continue
				}
				ast.Inspect(md.Decl.Body, func(n ast.Node) bool {
					call, ok := n.(*ast.CallExpr)
					if !ok {
						return true
					}
					sel, ok := call.Fun.(*ast.SelectorExpr)
					if !ok || sel.Sel.Name != md.Name {
						return true
					}
					fsel, ok := sel.X.(*ast.SelectorExpr)
					if !ok {
						return true
					}
					id, ok := fsel.X.(*ast.Ident)
					if !ok || id.Name != md.Recv || !fieldNames[fsel.Sel.Name] {
						return true
					}
					held[fsel.Sel.Name] = true
					same[md.Name] = true
					ways[sg.WayOf(md.Decl.Body.List, call, md.Recv, md.Name)] = true
					if firstLine == 0 {
						firstFile = md.From.Rel
						firstLine = sg.S.Line(call.Pos())
					}
					return true
				})
			}
			if len(held) != 1 || len(ways) == 0 {
				continue
			}
			can := sg.IfaceMethods(it)
			if len(same) > 0 && 2*len(same) < len(can) {
				continue
			}
			behavior := WrapPasses
			if !ways[WrapPasses] {
				if ways[WrapDecides] {
					behavior = WrapDecides
				} else {
					behavior = WrapRefuses
				}
			}
			per[key{t, it}] = WrapRow{Behavior: behavior, Iface: it, StructType: t, File: firstFile, Line: firstLine}
		}
	}
	rows := make([]WrapRow, 0, len(per))
	for _, row := range per {
		rows = append(rows, row)
	}
	sort.Slice(rows, func(i, j int) bool {
		if rows[i].Iface.Name != rows[j].Iface.Name {
			return rows[i].Iface.Name < rows[j].Iface.Name
		}
		return rows[i].StructType.Name < rows[j].StructType.Name
	})
	return rows
}

func (sg *Facts) ExprText(e ast.Expr) string {
	var b strings.Builder
	_ = printer.Fprint(&b, sg.S.Fset, e)
	return b.String()
}

func (sg *Facts) IsSyncOnceExpr(e ast.Expr, from *Source) bool {
	e = UnwrapParen(e)
	for {
		switch t := e.(type) {
		case *ast.StarExpr:
			e = UnwrapParen(t.X)
		case *ast.UnaryExpr:
			if t.Op != token.AND {
				return false
			}
			e = UnwrapParen(t.X)
		case *ast.CompositeLit:
			if t.Type == nil {
				return false
			}
			e = UnwrapParen(t.Type)
		case *ast.CallExpr:
			id, ok := t.Fun.(*ast.Ident)
			if !ok || id.Name != "new" || len(t.Args) != 1 {
				return false
			}
			e = UnwrapParen(t.Args[0])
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
	p, ok := from.Imports[id.Name]
	return ok && p == "sync"
}

func (sg *Facts) BodyRecordName(b *BodyRef) string {
	if b.RecvType != nil {
		return b.From.Module + "." + b.RecvShort
	}
	return b.From.Module
}

func (sg *Facts) FuncResult(fn *FuncInfo) *TypeInfo {
	if fn == nil || fn.Decl.Type.Results == nil || len(fn.Decl.Type.Results.List) == 0 {
		return nil
	}
	return sg.TypeInfoOf(fn.Decl.Type.Results.List[0].Type, fn.From)
}

func (sg *Facts) MethodResult(md *MethodInfo) *TypeInfo {
	if md == nil || md.Decl.Type.Results == nil || len(md.Decl.Type.Results.List) == 0 {
		return nil
	}
	return sg.TypeInfoOf(md.Decl.Type.Results.List[0].Type, md.From)
}

func (sg *Facts) FieldType(t *TypeInfo, name string) *TypeInfo {
	if t == nil {
		return nil
	}
	for _, f := range sg.Fields[t] {
		if f.Name == name {
			return f.Info
		}
	}
	for _, f := range sg.Fields[t] {
		if f.Embedded && f.Info != nil {
			if got := sg.FieldType(f.Info, name); got != nil {
				return got
			}
		}
	}
	return nil
}

func (sg *Facts) InferType(e ast.Expr, env map[string]*TypeInfo, from *Source) *TypeInfo {
	if e == nil {
		return nil
	}
	e = UnwrapParen(e)
	switch t := e.(type) {
	case *ast.Ident:
		return env[t.Name]
	case *ast.StarExpr:
		return sg.InferType(t.X, env, from)
	case *ast.UnaryExpr:
		if t.Op == token.AND {
			return sg.InferType(t.X, env, from)
		}
	case *ast.CompositeLit:
		return sg.TypeInfoOf(t.Type, from)
	case *ast.SelectorExpr:
		if id, ok := t.X.(*ast.Ident); ok {
			if _, ok := from.Imports[id.Name]; ok {
				return nil
			}
			if base := env[id.Name]; base != nil {
				return sg.FieldType(base, t.Sel.Name)
			}
		}
		if base := sg.InferType(t.X, env, from); base != nil {
			return sg.FieldType(base, t.Sel.Name)
		}
	case *ast.CallExpr:
		if id, ok := t.Fun.(*ast.Ident); ok {
			if id.Name == "new" && len(t.Args) == 1 {
				return sg.TypeInfoOf(t.Args[0], from)
			}
			if id.Name == "make" {
				return nil
			}
			if local := sg.S.TypeOf(id.Name, from); local != nil {
				return local
			}
			if fn := sg.FuncsByDir[from.Dir+"\x00"+id.Name]; fn != nil {
				return sg.FuncResult(fn)
			}
			return nil
		}
		if sel, ok := t.Fun.(*ast.SelectorExpr); ok {
			if id, ok := sel.X.(*ast.Ident); ok {
				if p, ok := from.Imports[id.Name]; ok {
					if dir, local := sg.S.LocalDir(p); local {
						if fn := sg.FuncsByDir[dir+"\x00"+sel.Sel.Name]; fn != nil {
							return sg.FuncResult(fn)
						}
					}
					return nil
				}
			}
			if base := sg.InferType(sel.X, env, from); base != nil {
				if md := sg.MethodByName(base, sel.Sel.Name); md != nil {
					return sg.MethodResult(md)
				}
			}
		}
	case *ast.TypeAssertExpr:
		return sg.TypeInfoOf(t.Type, from)
	}
	return nil
}

func (sg *Facts) EnvOf(b *BodyRef) map[string]*TypeInfo {
	env := map[string]*TypeInfo{}
	if b.RecvType != nil && b.RecvName != "" {
		env[b.RecvName] = b.RecvType
	}
	if b.Decl.Type.Params != nil {
		for _, p := range b.Decl.Type.Params.List {
			t := sg.TypeInfoOf(p.Type, b.From)
			if t == nil {
				continue
			}
			for _, n := range p.Names {
				env[n.Name] = t
			}
		}
	}
	set := func(id *ast.Ident, t *TypeInfo) bool {
		if id == nil || t == nil || env[id.Name] == t {
			return false
		}
		env[id.Name] = t
		return true
	}
	for pass := 0; pass < 5; pass++ {
		changed := false
		ast.Inspect(b.Decl.Body, func(n ast.Node) bool {
			switch x := n.(type) {
			case *ast.AssignStmt:
				if len(x.Lhs) == len(x.Rhs) {
					for i, lhs := range x.Lhs {
						if id, ok := lhs.(*ast.Ident); ok {
							if set(id, sg.InferType(x.Rhs[i], env, b.From)) {
								changed = true
							}
						}
					}
				} else if len(x.Rhs) == 1 && len(x.Lhs) > 0 {
					if id, ok := x.Lhs[0].(*ast.Ident); ok {
						if set(id, sg.InferType(x.Rhs[0], env, b.From)) {
							changed = true
						}
					}
				}
			case *ast.ValueSpec:
				for i, name := range x.Names {
					var t *TypeInfo
					if x.Type != nil {
						t = sg.TypeInfoOf(x.Type, b.From)
					} else if len(x.Values) == len(x.Names) {
						t = sg.InferType(x.Values[i], env, b.From)
					} else if len(x.Values) == 1 && len(x.Names) > 1 && i == 0 {
						t = sg.InferType(x.Values[0], env, b.From)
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

// --- the helpers the signs of the own files share, they stand here once ---

// the kinds a type of a field, a parameter or an answer can be.
const (
	KindPlain     = iota // a basic type, an error, a date, an identifier: data, not a thing
	KindObject           // a struct, here or in a library, or a pointer to one
	KindInterface        // an interface with methods
	KindFunc             // a function type, named or plain
	KindContainer        // a slice, an array, a map, a channel
	KindUnknown          // the empty interface, or a type the reader does not see
)

var basicNames = map[string]bool{"string": true, "bool": true, "byte": true, "rune": true, "error": true,
	"int": true, "int8": true, "int16": true, "int32": true, "int64": true, "uint": true, "uint8": true,
	"uint16": true, "uint32": true, "uint64": true, "uintptr": true, "float32": true, "float64": true,
	"complex64": true, "complex128": true, "any": true}

// carrierPaths are the imports whose named types are a value the class only carries, not an object it adapts.
var carrierPaths = map[string]bool{"time": true, "errors": true, "context": true, "io": true, "io/fs": true,
	"io/ioutil": true, "os": true, "log": true, "log/slog": true, "bytes": true, "strings": true, "sync": true,
	"sync/atomic": true, "math/big": true, "regexp": true}

func IsCarrierPath(p string) bool {
	return carrierPaths[p] || strings.HasPrefix(p, "net/") || strings.HasSuffix(p, "/time") || strings.HasSuffix(p, "/errors") ||
		strings.Contains(p, "/log/") || strings.Contains(p, "/uuid") || strings.HasSuffix(p, "/log") ||
		strings.HasSuffix(p, "/logger") || strings.Contains(p, "/zap") || strings.Contains(p, "/logrus") ||
		strings.Contains(p, "/zerolog")
}

// KindOf says what the type of an expression is: an object, an interface, a function, data or a container.
func (sg *Facts) KindOf(e ast.Expr, from *Source, depth int) int {
	e = UnwrapParen(e)
	if star, ok := e.(*ast.StarExpr); ok {
		e = UnwrapParen(star.X)
	}
	switch t := e.(type) {
	case *ast.ArrayType, *ast.MapType, *ast.ChanType, *ast.Ellipsis:
		return KindContainer
	case *ast.FuncType:
		return KindFunc
	case *ast.InterfaceType:
		for _, m := range t.Methods.List {
			if _, ok := m.Type.(*ast.FuncType); ok {
				return KindInterface
			}
		}
		return KindUnknown // interface{} and any carry anything
	case *ast.IndexExpr:
		return sg.KindOf(t.X, from, depth)
	case *ast.IndexListExpr:
		return sg.KindOf(t.X, from, depth)
	case *ast.Ident:
		if basicNames[t.Name] {
			if t.Name == "any" {
				return KindUnknown
			}
			return KindPlain
		}
		if depth > 4 {
			return KindUnknown
		}
		if one := sg.S.TypeOf(t.Name, from); one != nil {
			return sg.KindOfSpec(one, depth+1)
		}
		return KindUnknown
	case *ast.SelectorExpr:
		id, ok := t.X.(*ast.Ident)
		if !ok {
			return KindUnknown
		}
		p, known := from.Imports[id.Name]
		if !known {
			return KindUnknown
		}
		if dir, local := sg.S.LocalDir(p); local {
			if one := sg.S.Types[dir+"\x00"+t.Sel.Name]; one != nil {
				return sg.KindOfSpec(one, depth+1)
			}
			return KindUnknown
		}
		if IsCarrierPath(p) {
			return KindPlain
		}
		return KindObject
	}
	return KindUnknown
}

func (sg *Facts) KindOfSpec(one *TypeInfo, depth int) int {
	if depth > 4 {
		return KindUnknown
	}
	switch t := one.Spec.Type.(type) {
	case *ast.StructType:
		return KindObject
	case *ast.InterfaceType:
		return sg.KindOf(t, one.From, depth+1)
	case *ast.FuncType:
		return KindFunc
	}
	return sg.KindOf(one.Spec.Type, one.From, depth+1)
}

// paramsOf names the parameters of a function or method.
func ParamsOf(decl *ast.FuncDecl) map[string]bool {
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

func (sg *Facts) IsPointerRecv(md *MethodInfo) bool {
	if md.Decl.Recv == nil || len(md.Decl.Recv.List) == 0 {
		return false
	}
	_, ok := UnwrapParen(md.Decl.Recv.List[0].Type).(*ast.StarExpr)
	return ok
}

// HeldKey names the type of one kept thing: the innermost element behind slices, maps and pointers.
func (sg *Facts) HeldKey(e ast.Expr, from *Source) string {
	for {
		e = UnwrapParen(e)
		if elt, ok := SliceOf(e); ok {
			e = elt
			continue
		}
		if _, val, ok := MapOf(e); ok {
			e = val
			continue
		}
		if star, ok := e.(*ast.StarExpr); ok {
			e = UnwrapParen(star.X)
			continue
		}
		break
	}
	if one := sg.TypeInfoOf(e, from); one != nil {
		return one.Name
	}
	return sg.ExprText(e)
}

// mapOf gives the key and value types of a map field.
func MapOf(e ast.Expr) (key, val ast.Expr, ok bool) {
	m, ok := UnwrapParen(e).(*ast.MapType)
	if !ok {
		return nil, nil, false
	}
	return m.Key, m.Value, true
}

// sliceOf gives the element type of a slice field.
func SliceOf(e ast.Expr) (elt ast.Expr, ok bool) {
	a, is := UnwrapParen(e).(*ast.ArrayType)
	if !is || a.Len != nil {
		return nil, false
	}
	return a.Elt, true
}

// funcResults lists the types a function gives back.
func FuncResults(decl *ast.FuncDecl) []ast.Expr {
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

// BelowTypes names the structs of this project that answer an interface.
func (sg *Facts) BelowTypes(iface *TypeInfo) []string {
	var out []string
	for _, t := range sg.Structs {
		r := sg.S.Records[t.Name]
		if r == nil {
			continue
		}
		for _, one := range r.Impl {
			if one == iface.Name {
				out = append(out, t.Name)
				break
			}
		}
	}
	sort.Strings(out)
	return out
}

// isNilCheck asks whether an expression tests a value against nil.
func IsNilCheck(b *ast.BinaryExpr) (ast.Expr, bool) {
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
