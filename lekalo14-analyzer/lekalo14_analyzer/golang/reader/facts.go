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

// WayOf says how a wrapper method treats the call it forwards, as in the Python signs.
func (sg *Facts) WayOf(steps []ast.Stmt, call *ast.CallExpr, recv, method string) string {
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
				return "proxy"
			}
			if sg.Passes(rest, method) {
				return "decorator"
			}
			return "chain_of_responsibility"
		}
		if sg.Holds([]ast.Node{step}, call) {
			return "decorator"
		}
		var last ast.Stmt
		if ifs, ok := step.(*ast.IfStmt); ok && !sg.Passes([]ast.Node{ifs}, method) {
			if n := len(ifs.Body.List); n > 0 {
				last = ifs.Body.List[n-1]
			}
		}
		if last != nil {
			if sg.IsRaise(last) {
				return "proxy"
			}
			if ret, ok := last.(*ast.ReturnStmt); ok {
				if len(ret.Results) == 0 {
					return "proxy"
				}
				lastVal := ret.Results[len(ret.Results)-1]
				if sg.IsPlain(lastVal) || sg.IsKept(lastVal, recv) {
					return "proxy"
				}
				return "chain_of_responsibility"
			}
		}
	}
	return "decorator"
}

type signRow struct {
	Kind       string
	Iface      *TypeInfo
	StructType *TypeInfo
	File       string
	Line       int
	Methods    map[string]bool
}

func (sg *Facts) decorators() {
	type key struct {
		st    *TypeInfo
		iface *TypeInfo
	}
	per := map[key]*signRow{}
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
			ways := map[string]bool{}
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
			kind := "decorator"
			if !ways["decorator"] {
				if ways["chain_of_responsibility"] {
					kind = "chain_of_responsibility"
				} else {
					kind = "proxy"
				}
			}
			per[key{t, it}] = &signRow{Kind: kind, Iface: it, StructType: t, File: firstFile, Line: firstLine, Methods: same}
		}
	}
	type gkey struct {
		Kind  string
		Iface *TypeInfo
	}
	groups := map[gkey][]*signRow{}
	for _, row := range per {
		groups[gkey{row.Kind, row.Iface}] = append(groups[gkey{row.Kind, row.Iface}], row)
	}
	for k, rows := range groups {
		sort.Slice(rows, func(i, j int) bool { return rows[i].StructType.Name < rows[j].StructType.Name })
		parts := make([]string, 0, len(rows))
		for _, row := range rows {
			parts = append(parts, row.StructType.Name)
		}
		first := rows[0]
		AddGroup(first.StructType.Name, k.Kind, k.Iface.Name, first.File, first.Line, parts)
	}
}

func (sg *Facts) CallsParam(body *ast.BlockStmt, param string) bool {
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

func (sg *Facts) ParamAssigned(body *ast.BlockStmt, param string) bool {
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
	e = UnwrapParen(e)
	if fl, ok := e.(*ast.FuncLit); ok {
		return fl
	}
	if call, ok := e.(*ast.CallExpr); ok && len(call.Args) == 1 {
		if fl, ok := UnwrapParen(call.Args[0]).(*ast.FuncLit); ok {
			return fl
		}
	}
	return nil
}

func (sg *Facts) FuncLitCallsParam(fl *ast.FuncLit, param string) bool {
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
	return sg.CallsParam(fl.Body, param)
}

func (sg *Facts) ExprReturnsFuncCalling(e ast.Expr, param string, funcs map[string]*ast.FuncLit) bool {
	e = UnwrapParen(e)
	switch x := e.(type) {
	case *ast.FuncLit:
		return sg.FuncLitCallsParam(x, param)
	case *ast.Ident:
		if fl := funcs[x.Name]; fl != nil {
			return sg.FuncLitCallsParam(fl, param)
		}
	case *ast.CallExpr:
		for _, arg := range x.Args {
			if sg.ExprReturnsFuncCalling(arg, param, funcs) {
				return true
			}
		}
	}
	return false
}

func (sg *Facts) ReturnsFuncCalling(decl *ast.FuncDecl, param string) bool {
	if sg.ParamAssigned(decl.Body, param) {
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
			if sg.ExprReturnsFuncCalling(res, param, funcs) {
				found = true
				return false
			}
		}
		return !found
	})
	return found
}

func (sg *Facts) TypeName(e ast.Expr, from *Source) string {
	if t := sg.TypeInfoOf(e, from); t != nil {
		return t.Name
	}
	if sel, ok := UnwrapParen(e).(*ast.SelectorExpr); ok {
		if id, ok := sel.X.(*ast.Ident); ok {
			if p, ok := from.Imports[id.Name]; ok {
				return p + "." + sel.Sel.Name
			}
		}
	}
	return sg.S.TypeText(e, from)
}

func (sg *Facts) middleware() {
	byType := map[string][]*FuncInfo{}
	for _, b := range sg.Bodies {
		if b.Decl.Recv != nil || b.Decl.Body == nil {
			continue
		}
		if CountFields(b.Decl.Type.Params) != 1 || CountFields(b.Decl.Type.Results) != 1 {
			continue
		}
		param := FirstFieldName(b.Decl.Type.Params)
		if param == "" {
			continue
		}
		pt := sg.TypeName(b.Decl.Type.Params.List[0].Type, b.From)
		rt := sg.TypeName(b.Decl.Type.Results.List[0].Type, b.From)
		if pt == "" || pt != rt {
			continue
		}
		if !sg.ReturnsFuncCalling(b.Decl, param) {
			continue
		}
		byType[pt] = append(byType[pt], &FuncInfo{Name: b.FullName, Short: b.Short, Decl: b.Decl, From: b.From, Line: b.Line})
	}
	for typ, list := range byType {
		if len(list) < 3 {
			continue
		}
		sort.Slice(list, func(i, j int) bool { return list[i].Name < list[j].Name })
		parts := make([]string, 0, len(list))
		for _, fn := range list {
			parts = append(parts, fn.Name)
		}
		first := list[0]
		rec := sg.S.Records[first.From.Module]
		if rec == nil {
			continue
		}
		AddGroup(rec.Name, "decorator", typ, first.From.Rel, first.Line, parts)
	}
}

func (sg *Facts) ExprText(e ast.Expr) string {
	var b strings.Builder
	_ = printer.Fprint(&b, sg.S.Fset, e)
	return b.String()
}

func (sg *Facts) BodyCallsOn(body ast.Node, name, method string) bool {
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

func (sg *Facts) BodyCallsOnIndex(body ast.Node, recv, field, method string) bool {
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

func (sg *Facts) composites() {
	type key struct {
		st    *TypeInfo
		iface *TypeInfo
	}
	per := map[key]*signRow{}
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
			sliceFields := map[string]bool{}
			for _, f := range sg.Fields[t] {
				if f.Slice && f.Elem == it {
					sliceFields[f.Name] = true
				}
			}
			if len(sliceFields) == 0 {
				continue
			}
			for _, md := range sg.Methods[t] {
				if md.Decl.Body == nil || md.Recv == "" {
					continue
				}
				found := false
				ast.Inspect(md.Decl.Body, func(n ast.Node) bool {
					rs, ok := n.(*ast.RangeStmt)
					if !ok {
						return true
					}
					fs, ok := rs.X.(*ast.SelectorExpr)
					if !ok {
						return true
					}
					id, ok := fs.X.(*ast.Ident)
					if !ok || id.Name != md.Recv || !sliceFields[fs.Sel.Name] {
						return true
					}
					if rs.Value != nil {
						if id, ok := rs.Value.(*ast.Ident); ok && sg.BodyCallsOn(rs.Body, id.Name, md.Name) {
							found = true
							return false
						}
					} else if sg.BodyCallsOnIndex(rs.Body, md.Recv, fs.Sel.Name, md.Name) {
						found = true
						return false
					}
					return true
				})
				if found {
					k := key{t, it}
					if _, ok := per[k]; !ok {
						per[k] = &signRow{Kind: "composite", Iface: it, StructType: t, File: md.From.Rel, Line: md.Line}
					}
					break
				}
			}
		}
	}
	groups := map[*TypeInfo][]*signRow{}
	for _, row := range per {
		groups[row.Iface] = append(groups[row.Iface], row)
	}
	for it, rows := range groups {
		sort.Slice(rows, func(i, j int) bool { return rows[i].StructType.Name < rows[j].StructType.Name })
		parts := make([]string, 0, len(rows))
		for _, row := range rows {
			parts = append(parts, row.StructType.Name)
		}
		first := rows[0]
		AddGroup(first.StructType.Name, "composite", it.Name, first.File, first.Line, parts)
	}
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

func (sg *Facts) IsSyncOnceVar(v *VarInfo) bool {
	if v.Typ != nil {
		return sg.IsSyncOnceExpr(v.Typ, v.From)
	}
	return v.Value != nil && sg.IsSyncOnceExpr(v.Value, v.From)
}

func (sg *Facts) BodyRecordName(b *BodyRef) string {
	if b.RecvType != nil {
		return b.From.Module + "." + b.RecvShort
	}
	return b.From.Module
}

func (sg *Facts) ReturnsVar(b *BodyRef, v *VarInfo) bool {
	found := false
	ast.Inspect(b.Decl.Body, func(n ast.Node) bool {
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
					if got := sg.LookupVar(b.From, id.Name); got == v {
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

func (sg *Facts) singletons() {
	type hit struct {
		v    *VarInfo
		From *Source
		Line int
	}
	var hits []hit
	for _, b := range sg.Bodies {
		if b.Decl.Body == nil {
			continue
		}
		ast.Inspect(b.Decl.Body, func(n ast.Node) bool {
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
			once := sg.LookupVar(b.From, id.Name)
			if once == nil || !sg.IsSyncOnceVar(once) {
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
					v := sg.LookupVar(b.From, vid.Name)
					if v == nil || v == once {
						continue
					}
					hits = append(hits, hit{v: v, From: b.From, Line: sg.S.Line(a.Pos())})
				}
				return true
			})
			return true
		})
	}
	type made struct {
		v    *VarInfo
		From *Source
		Line int
	}
	madeBy := map[*VarInfo]*made{}
	var order []*VarInfo
	for _, h := range hits {
		if _, ok := madeBy[h.v]; !ok {
			madeBy[h.v] = &made{v: h.v, From: h.From, Line: h.Line}
			order = append(order, h.v)
		}
	}
	for _, v := range order {
		var givers []*BodyRef
		for _, b := range sg.Bodies {
			if b.Decl.Body == nil || b.From.Dir != v.From.Dir {
				continue
			}
			if sg.ReturnsVar(b, v) {
				givers = append(givers, b)
			}
		}
		if len(givers) != 1 {
			continue
		}
		h := madeBy[v]
		if t := sg.TypeInfoOf(v.Typ, v.From); t != nil && !IsInterface(t) && sg.S.Records[t.Name] != nil {
			AddGroup(t.Name, "singleton", t.Name, h.From.Rel, h.Line, []string{t.Name})
			continue
		}
		giver := givers[0]
		name := giver.FullName
		AddGroup(sg.BodyRecordName(giver), "singleton", name, h.From.Rel, h.Line, []string{name})
	}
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

func (sg *Facts) IsNextMethod(md *MethodInfo) bool {
	if md == nil || md.Name != "Next" || md.Decl.Body == nil {
		return false
	}
	if CountFields(md.Decl.Type.Params) != 0 || CountFields(md.Decl.Type.Results) != 1 {
		return false
	}
	if md.Decl.Type.Results == nil || len(md.Decl.Type.Results.List) == 0 {
		return false
	}
	return sg.S.TypeText(md.Decl.Type.Results.List[0].Type, md.From) == "bool"
}

func (sg *Facts) IsValueMethod(md *MethodInfo) bool {
	if md == nil || md.Decl.Body == nil || md.Recv == "" {
		return false
	}
	if CountFields(md.Decl.Type.Params) != 0 || CountFields(md.Decl.Type.Results) != 1 {
		return false
	}
	found := false
	ast.Inspect(md.Decl.Body, func(n ast.Node) bool {
		ret, ok := n.(*ast.ReturnStmt)
		if !ok {
			return true
		}
		for _, res := range ret.Results {
			ast.Inspect(res, func(x ast.Node) bool {
				if sel, ok := x.(*ast.SelectorExpr); ok {
					if id, ok := sel.X.(*ast.Ident); ok && id.Name == md.Recv {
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

func (sg *Facts) ValueMethods(t *TypeInfo) map[string]bool {
	out := map[string]bool{}
	for i := range sg.Methods[t] {
		md := &sg.Methods[t][i]
		if md.Name != "Next" && sg.IsValueMethod(md) {
			out[md.Name] = true
		}
	}
	return out
}

func (sg *Facts) IsIterSeqType(e ast.Expr, from *Source) bool {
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
	if !ok || (sel.Sel.Name != "Seq" && sel.Sel.Name != "Seq2") {
		return false
	}
	id, ok := sel.X.(*ast.Ident)
	if !ok {
		return false
	}
	p, ok := from.Imports[id.Name]
	return ok && p == "iter"
}

func (sg *Facts) MethodReturnsIterSeq(md *MethodInfo) bool {
	if md == nil || md.Decl.Type.Results == nil {
		return false
	}
	for _, r := range md.Decl.Type.Results.List {
		if sg.IsIterSeqType(r.Type, md.From) {
			return true
		}
	}
	return false
}

func (sg *Facts) NextCall(e ast.Expr) *ast.CallExpr {
	if e == nil {
		return nil
	}
	c, ok := UnwrapParen(e).(*ast.CallExpr)
	if !ok {
		return nil
	}
	sel, ok := c.Fun.(*ast.SelectorExpr)
	if !ok || sel.Sel.Name != "Next" {
		return nil
	}
	return c
}

func (sg *Facts) NextCallStmt(st ast.Stmt) *ast.CallExpr {
	e, ok := st.(*ast.ExprStmt)
	if !ok {
		return nil
	}
	return sg.NextCall(e.X)
}

func (sg *Facts) AllTypes() []*TypeInfo {
	out := make([]*TypeInfo, 0, len(sg.S.Types))
	for _, t := range sg.S.Types {
		out = append(out, t)
	}
	sort.Slice(out, func(i, j int) bool { return out[i].Name < out[j].Name })
	return out
}

func (sg *Facts) iterators() {
	found := map[*TypeInfo]*MethodInfo{}
	for _, t := range sg.AllTypes() {
		if IsInterface(t) {
			continue
		}
		for i := range sg.Methods[t] {
			md := &sg.Methods[t][i]
			if sg.MethodReturnsIterSeq(md) {
				if _, ok := found[t]; !ok {
					found[t] = md
				}
			}
		}
	}
	candidates := map[*TypeInfo]*MethodInfo{}
	values := map[*TypeInfo]map[string]bool{}
	for _, t := range sg.AllTypes() {
		if IsInterface(t) {
			continue
		}
		md := sg.MethodByName(t, "Next")
		if !sg.IsNextMethod(md) {
			continue
		}
		vals := sg.ValueMethods(t)
		if len(vals) == 0 {
			continue
		}
		candidates[t] = md
		values[t] = vals
	}
	for _, b := range sg.Bodies {
		if b.Decl.Body == nil || len(candidates) == 0 {
			continue
		}
		env := sg.EnvOf(b)
		ast.Inspect(b.Decl.Body, func(n ast.Node) bool {
			fs, ok := n.(*ast.ForStmt)
			if !ok {
				return true
			}
			call := sg.NextCall(fs.Cond)
			if call == nil {
				call = sg.NextCallStmt(fs.Post)
			}
			if call == nil {
				return true
			}
			sel := call.Fun.(*ast.SelectorExpr)
			t := sg.InferType(sel.X, env, b.From)
			if t == nil {
				return true
			}
			nextMd, ok := candidates[t]
			if !ok {
				return true
			}
			key := sg.ExprText(sel.X)
			used := false
			ast.Inspect(fs.Body, func(x ast.Node) bool {
				c, ok := x.(*ast.CallExpr)
				if !ok {
					return true
				}
				s, ok := c.Fun.(*ast.SelectorExpr)
				if !ok || !values[t][s.Sel.Name] || sg.ExprText(s.X) != key {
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
		AddGroup(t.Name, "iterator", t.Name, md.From.Rel, md.Line, []string{t.Name})
	}
}

func (sg *Facts) ResolveFuncValue(e ast.Expr, from *Source) string {
	e = UnwrapParen(e)
	switch t := e.(type) {
	case *ast.Ident:
		if fn := sg.FuncsByDir[from.Dir+"\x00"+t.Name]; fn != nil {
			return fn.Name
		}
	case *ast.SelectorExpr:
		id, ok := t.X.(*ast.Ident)
		if !ok {
			return ""
		}
		p, ok := from.Imports[id.Name]
		if !ok {
			return ""
		}
		dir, local := sg.S.LocalDir(p)
		if !local {
			return ""
		}
		if fn := sg.FuncsByDir[dir+"\x00"+t.Sel.Name]; fn != nil {
			return fn.Name
		}
	}
	return ""
}

type tableInfo struct {
	Name  string
	Vi    *VarInfo
	Parts []string
}

func (sg *Facts) ResolveTable(e ast.Expr, from *Source, tables map[string]*tableInfo) *tableInfo {
	e = UnwrapParen(e)
	switch t := e.(type) {
	case *ast.Ident:
		vi := sg.LookupVar(from, t.Name)
		if vi == nil {
			return nil
		}
		return tables[vi.From.Module+"."+vi.Name]
	case *ast.SelectorExpr:
		id, ok := t.X.(*ast.Ident)
		if !ok {
			return nil
		}
		p, ok := from.Imports[id.Name]
		if !ok {
			return nil
		}
		dir, local := sg.S.LocalDir(p)
		if !local {
			return nil
		}
		vi := sg.Vars[dir+"\x00"+t.Sel.Name]
		if vi == nil {
			return nil
		}
		return tables[vi.From.Module+"."+vi.Name]
	}
	return nil
}

func IsConstantKey(e ast.Expr) bool {
	e = UnwrapParen(e)
	if _, ok := e.(*ast.BasicLit); ok {
		return true
	}
	if id, ok := e.(*ast.Ident); ok {
		return id.Name == "true" || id.Name == "false" || id.Name == "nil"
	}
	return false
}

func (sg *Facts) strategies() {
	tables := map[string]*tableInfo{}
	for _, vi := range sg.VarList {
		cl, ok := UnwrapParen(vi.Value).(*ast.CompositeLit)
		if !ok {
			continue
		}
		typ := cl.Type
		if typ == nil {
			typ = vi.Typ
		}
		if typ == nil {
			continue
		}
		var values []ast.Expr
		switch UnwrapParen(typ).(type) {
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
			if _, ok := UnwrapParen(one).(*ast.FuncLit); ok {
				continue
			}
			name := sg.ResolveFuncValue(one, vi.From)
			if name == "" {
				valid = false
				break
			}
			parts = append(parts, name)
		}
		if !valid {
			continue
		}
		parts = UniqueSorted(parts)
		if len(parts) < 3 {
			continue
		}
		tables[vi.From.Module+"."+vi.Name] = &tableInfo{Name: vi.From.Module + "." + vi.Name, Vi: vi, Parts: parts}
	}
	type site struct {
		From *Source
		Line int
	}
	first := map[*tableInfo]*site{}
	record := func(t *tableInfo, from *Source, line int) {
		if t == nil {
			return
		}
		if _, ok := first[t]; !ok {
			first[t] = &site{From: from, Line: line}
		}
	}
	for _, b := range sg.Bodies {
		if b.Decl.Body == nil {
			continue
		}
		aliases := map[string]*tableInfo{}
		ast.Inspect(b.Decl.Body, func(n ast.Node) bool {
			switch x := n.(type) {
			case *ast.AssignStmt:
				if len(x.Lhs) == len(x.Rhs) {
					for i, lhs := range x.Lhs {
						id, ok := lhs.(*ast.Ident)
						if !ok {
							continue
						}
						var t *tableInfo
						if idx, ok := UnwrapParen(x.Rhs[i]).(*ast.IndexExpr); ok && !IsConstantKey(idx.Index) {
							t = sg.ResolveTable(idx.X, b.From, tables)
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
						if idx, ok := UnwrapParen(x.Rhs[0]).(*ast.IndexExpr); ok && !IsConstantKey(idx.Index) {
							t = sg.ResolveTable(idx.X, b.From, tables)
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
						if idx, ok := UnwrapParen(x.Values[i]).(*ast.IndexExpr); ok && !IsConstantKey(idx.Index) {
							t = sg.ResolveTable(idx.X, b.From, tables)
						}
					} else if len(x.Values) == 1 && len(x.Names) > 1 && i == 0 {
						if idx, ok := UnwrapParen(x.Values[0]).(*ast.IndexExpr); ok && !IsConstantKey(idx.Index) {
							t = sg.ResolveTable(idx.X, b.From, tables)
						}
					}
					if t != nil {
						aliases[name.Name] = t
					} else {
						delete(aliases, name.Name)
					}
				}
			case *ast.CallExpr:
				if idx, ok := UnwrapParen(x.Fun).(*ast.IndexExpr); ok {
					if !IsConstantKey(idx.Index) {
						record(sg.ResolveTable(idx.X, b.From, tables), b.From, sg.S.Line(x.Pos()))
					}
				} else if id, ok := UnwrapParen(x.Fun).(*ast.Ident); ok {
					record(aliases[id.Name], b.From, sg.S.Line(x.Pos()))
				}
			}
			return true
		})
	}
	for t, at := range first {
		rec := sg.S.Records[at.From.Module]
		if rec == nil {
			continue
		}
		AddGroup(rec.Name, "strategy", t.Name, at.From.Rel, at.Line, t.Parts)
	}
}

func (sg *Facts) CalleeName(call *ast.CallExpr, from *Source, env map[string]*TypeInfo) string {
	switch f := UnwrapParen(call.Fun).(type) {
	case *ast.Ident:
		if fn := sg.FuncsByDir[from.Dir+"\x00"+f.Name]; fn != nil {
			return fn.Name
		}
	case *ast.SelectorExpr:
		if id, ok := f.X.(*ast.Ident); ok {
			if _, local := env[id.Name]; local {
				if base := env[id.Name]; base != nil {
					if md := sg.MethodByName(base, f.Sel.Name); md != nil {
						return sg.MethodFullName(md)
					}
				}
			} else if p, ok := from.Imports[id.Name]; ok {
				if dir, local := sg.S.LocalDir(p); local {
					if fn := sg.FuncsByDir[dir+"\x00"+f.Sel.Name]; fn != nil {
						return fn.Name
					}
				}
				return ""
			}
		}
		if base := sg.InferType(f.X, env, from); base != nil {
			if md := sg.MethodByName(base, f.Sel.Name); md != nil {
				return sg.MethodFullName(md)
			}
		}
	}
	return ""
}

func (sg *Facts) EndsFlow(list []ast.Stmt) bool {
	if len(list) == 0 {
		return false
	}
	last := list[len(list)-1]
	switch last.(type) {
	case *ast.ReturnStmt, *ast.BranchStmt:
		return true
	}
	return sg.IsRaise(last)
}

func (sg *Facts) pipes() {
	for _, b := range sg.Bodies {
		if b.Decl.Body == nil {
			continue
		}
		env := sg.EnvOf(b)
		kept := map[string][]string{}
		var through func(ast.Expr, string) []string
		through = func(e ast.Expr, name string) []string {
			call, ok := UnwrapParen(e).(*ast.CallExpr)
			if !ok {
				return nil
			}
			var inner []string
			hasName := false
			for _, arg := range call.Args {
				if id, ok := UnwrapParen(arg).(*ast.Ident); ok && id.Name == name {
					hasName = true
				}
				if c, ok := UnwrapParen(arg).(*ast.CallExpr); ok && len(inner) == 0 {
					if ch := through(c, name); len(ch) > 0 {
						inner = ch
					}
				}
			}
			callee := sg.CalleeName(call, b.From, env)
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
					if x.Else == nil && !sg.EndsFlow(x.Body.List) {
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
		read(b.Decl.Body.List)
		for _, steps := range kept {
			if len(UniqueSorted(steps)) < 2 {
				continue
			}
			all := UniqueSorted(steps)
			var parts []string
			for _, one := range all {
				if one != b.FullName {
					parts = append(parts, one)
				}
			}
			if len(parts) < 3 {
				continue
			}
			AddGroup(sg.BodyRecordName(b), "pipes_and_filters", b.FullName, b.From.Rel, b.Line, parts)
		}
	}
	sg.channelPipes()
}

func (sg *Facts) IsStage(b *BodyRef) bool {
	if b.Decl.Body == nil {
		return false
	}
	if CountFields(b.Decl.Type.Params) != 1 || CountFields(b.Decl.Type.Results) != 1 {
		return false
	}
	p, ok := UnwrapParen(b.Decl.Type.Params.List[0].Type).(*ast.ChanType)
	if !ok {
		return false
	}
	r, ok := UnwrapParen(b.Decl.Type.Results.List[0].Type).(*ast.ChanType)
	if !ok {
		return false
	}
	return sg.S.TypeText(p.Value, b.From) == sg.S.TypeText(r.Value, b.From)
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

func (sg *Facts) ChannelChain(b *BodyRef, stages map[string]bool, strict bool) []string {
	typeEnv := sg.EnvOf(b)
	chEnv := map[string][]string{}
	if b.Decl.Type.Params != nil {
		for _, p := range b.Decl.Type.Params.List {
			if _, ok := UnwrapParen(p.Type).(*ast.ChanType); !ok {
				continue
			}
			for _, n := range p.Names {
				chEnv[n.Name] = nil
			}
		}
	}
	best := []string{}
	consider := func(chain []string) {
		if len(UniqueSorted(chain)) > len(UniqueSorted(best)) {
			best = append([]string{}, chain...)
		}
	}
	var chainFrom func(ast.Expr, map[string][]string) ([]string, bool)
	chainFrom = func(e ast.Expr, env map[string][]string) ([]string, bool) {
		e = UnwrapParen(e)
		switch x := e.(type) {
		case *ast.Ident:
			if c, ok := env[x.Name]; ok {
				return append([]string{}, c...), true
			}
		case *ast.CallExpr:
			callee := sg.CalleeName(x, b.From, typeEnv)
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
						} else if rid, ok := UnwrapParen(x.Rhs[i]).(*ast.Ident); ok {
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
							if _, ok := UnwrapParen(vs.Type).(*ast.ChanType); ok {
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
	walk(b.Decl.Body.List, chEnv)
	return best
}

func (sg *Facts) channelPipes() {
	stages := map[string]bool{}
	stageBodies := map[string]*BodyRef{}
	for _, b := range sg.Bodies {
		if sg.IsStage(b) {
			stages[b.FullName] = true
			stageBodies[b.FullName] = b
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
		body := sg.ChannelChain(b, stages, true)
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
		chain = Dedupe(chain)
		memo[name] = chain
		return chain
	}
	for name, b := range stageBodies {
		chain := Dedupe(stageChain(name))
		if len(chain) < 3 {
			continue
		}
		AddGroup(sg.BodyRecordName(b), "pipes_and_filters", name, b.From.Rel, b.Line, chain)
	}
	for _, b := range sg.Bodies {
		if _, ok := stageBodies[b.FullName]; ok {
			continue
		}
		chain := Dedupe(sg.ChannelChain(b, stages, false))
		if len(chain) < 3 {
			continue
		}
		AddGroup(sg.BodyRecordName(b), "pipes_and_filters", b.FullName, b.From.Rel, b.Line, chain)
	}
}

func (sg *Facts) IsStruct(t *TypeInfo) bool {
	if t == nil {
		return false
	}
	_, ok := t.Spec.Type.(*ast.StructType)
	return ok
}

func (sg *Facts) visitors() {
	found := map[*TypeInfo]bool{}
	for _, b := range sg.Bodies {
		if b.Decl.Body == nil || b.RecvType == nil || b.RecvName == "" || !sg.IsStruct(b.RecvType) {
			continue
		}
		params := map[string]bool{}
		if b.Decl.Type.Params != nil {
			for _, p := range b.Decl.Type.Params.List {
				for _, n := range p.Names {
					params[n.Name] = true
				}
			}
		}
		if len(params) == 0 {
			continue
		}
		ast.Inspect(b.Decl.Body, func(n ast.Node) bool {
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
			arg := UnwrapParen(call.Args[0])
			if un, ok := arg.(*ast.UnaryExpr); ok && un.Op == token.AND {
				arg = UnwrapParen(un.X)
			}
			self, ok := arg.(*ast.Ident)
			if !ok || self.Name != b.RecvName {
				return true
			}
			if !found[b.RecvType] {
				found[b.RecvType] = true
				AddGroup(b.RecvType.Name, "visitor", b.RecvType.Name, b.From.Rel, sg.S.Line(call.Pos()), []string{b.RecvType.Name})
			}
			return false
		})
	}
}

func (sg *Facts) states() {
	for _, it := range sg.Ifaces {
		var impls []*TypeInfo
		implSet := map[*TypeInfo]bool{}
		for _, t := range sg.Structs {
			r := sg.S.Records[t.Name]
			if r == nil {
				continue
			}
			for _, one := range r.Impl {
				if one == it.Name {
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
			Ctx   *TypeInfo
			Field string
		}
		var contexts []ctxField
		for _, c := range sg.Structs {
			for _, f := range sg.Fields[c] {
				if f.Direct == it {
					contexts = append(contexts, ctxField{Ctx: c, Field: f.Name})
				}
			}
		}
		if len(contexts) == 0 {
			continue
		}
		for _, cf := range contexts {
			setters := map[*TypeInfo]bool{}
			assigned := map[*TypeInfo]bool{}
			var firstFrom *Source
			firstLine := 0
			for _, b := range sg.Bodies {
				if b.Decl.Body == nil || b.RecvType == nil || !implSet[b.RecvType] {
					continue
				}
				env := sg.EnvOf(b)
				ast.Inspect(b.Decl.Body, func(n ast.Node) bool {
					a, ok := n.(*ast.AssignStmt)
					if !ok || len(a.Lhs) != len(a.Rhs) {
						return true
					}
					for i, lhs := range a.Lhs {
						sel, ok := lhs.(*ast.SelectorExpr)
						if !ok || sel.Sel.Name != cf.Field {
							continue
						}
						if sg.InferType(sel.X, env, b.From) != cf.Ctx {
							continue
						}
						val := sg.InferType(a.Rhs[i], env, b.From)
						if val == nil || !implSet[val] {
							continue
						}
						setters[b.RecvType] = true
						assigned[val] = true
						if firstLine == 0 {
							firstFrom = b.From
							firstLine = sg.S.Line(a.Pos())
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
				parts = append(parts, t.Name)
			}
			rec := sg.S.Records[cf.Ctx.Name]
			if rec == nil {
				rec = sg.S.Records[it.Name]
			}
			if rec == nil {
				continue
			}
			AddGroup(rec.Name, "state", it.Name, firstFrom.Rel, firstLine, parts)
		}
	}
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

func (sg *Facts) stateFunctions() {
	for _, t := range sg.S.Types {
		ft, ok := t.Spec.Type.(*ast.FuncType)
		if !ok {
			continue
		}
		if CountFields(ft.Params) != 1 || CountFields(ft.Results) != 1 {
			continue
		}
		ptr, ok := UnwrapParen(ft.Params.List[0].Type).(*ast.StarExpr)
		if !ok {
			continue
		}
		context := sg.TypeInfoOf(ptr.X, t.From)
		if context == nil {
			continue
		}
		res, ok := UnwrapParen(ft.Results.List[0].Type).(*ast.Ident)
		if !ok || res.Name != t.Spec.Name.Name {
			continue
		}
		var fns []*BodyRef
		for _, b := range sg.Bodies {
			if b.Decl.Recv != nil || b.From.Dir != t.From.Dir {
				continue
			}
			if CountFields(b.Decl.Type.Params) != 1 || CountFields(b.Decl.Type.Results) != 1 {
				continue
			}
			p, ok := UnwrapParen(b.Decl.Type.Params.List[0].Type).(*ast.StarExpr)
			if !ok {
				continue
			}
			if sg.S.TypeText(p.X, b.From) != sg.S.TypeText(ptr.X, t.From) {
				continue
			}
			if sg.S.TypeText(b.Decl.Type.Results.List[0].Type, b.From) != sg.S.TypeText(ft.Results.List[0].Type, t.From) {
				continue
			}
			fns = append(fns, b)
		}
		if len(fns) < 3 {
			continue
		}
		parts := make([]string, 0, len(fns))
		for _, b := range fns {
			parts = append(parts, b.FullName)
		}
		AddGroup(t.Name, "state", t.Name, t.From.Rel, sg.S.Line(t.Spec.Pos()), parts)
	}
}

// legacy runs the sign methods that still live in this file until they move to their pattern packages.
func (sg *Facts) legacy() {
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
}
