package registry

import (
	"go/ast"
	"lekalo14/analyzer/golang/reader"
)

// Registry: a type keeps a map of objects or functions under string names; one method puts its
// own parameter in under a name that is a parameter or read from the kept thing, another method
// hands the kept thing back by its parameter as the key, without making a missing entry. A map
// of data, of ints, or filled only by a constructor, is a table, not a registry.

func (sg *sign) collect() {
	for _, t := range sg.Structs {
		if sg.S.Records[t.Name] == nil {
			continue
		}
		for _, f := range sg.Fields[t] {
			if f.Embedded {
				continue
			}
			key, val, ok := reader.MapOf(f.Typ)
			if !ok || !isStringKey(key, f.From, sg) {
				continue
			}
			switch sg.KindOf(val, f.From, 0) {
			case reader.KindObject, reader.KindInterface, reader.KindFunc:
			default:
				continue
			}
			puts, getters := registryFacts(sg, t, f)
			if len(puts) == 0 || len(getters) == 0 {
				continue
			}
			hit := false
			for _, g := range getters {
				for _, p := range puts {
					if p.method != g.method && registryVisible(sg, t, p.method) && registryVisible(sg, t, g.method) {
						hit = true
					}
				}
			}
			if !hit {
				continue
			}
			parts := []string{t.Name}
			if iface := sg.InterfaceOf(val, f.From); iface != nil {
				parts = append(parts, sg.BelowTypes(iface)...)
			}
			sg.add(t.Name, "registry", t.Name, getters[0].From.Rel, getters[0].Line, parts)
			break
		}
	}
}

// registryVisible says a method is exported or is called from a method of another type.
func registryVisible(sg *sign, t *reader.TypeInfo, name string) bool {
	if name != "" && name[0] >= 'A' && name[0] <= 'Z' {
		return true
	}
	for _, u := range sg.Structs {
		if u == t || u.From == nil || t.From == nil || u.From.Dir != t.From.Dir {
			continue
		}
		for i := range sg.Methods[u] {
			md := &sg.Methods[u][i]
			if md.Decl.Body == nil {
				continue
			}
			found := false
			ast.Inspect(md.Decl.Body, func(n ast.Node) bool {
				if sel, ok := n.(*ast.SelectorExpr); ok && sel.Sel.Name == name {
					found = true
					return false
				}
				return true
			})
			if found {
				return true
			}
		}
	}
	return false
}

type registryPut struct {
	method string
	From   *reader.Source
	Line   int
}

type registryGet struct {
	method string
	From   *reader.Source
	Line   int
}

func registryFacts(sg *sign, t *reader.TypeInfo, f reader.FieldInfo) ([]registryPut, []registryGet) {
	var puts []registryPut
	var getters []registryGet
	for i := range sg.Methods[t] {
		md := &sg.Methods[t][i]
		if md.Decl.Body == nil || md.Recv == "" {
			continue
		}
		params := reader.ParamsOf(md.Decl)
		seenPut := false
		for _, st := range reader.FlattenStmts(md.Decl.Body) {
			a, ok := st.(*ast.AssignStmt)
			if !ok {
				continue
			}
			if len(a.Lhs) != 1 || len(a.Rhs) != 1 {
				continue
			}
			idx, ok := reader.UnwrapParen(a.Lhs[0]).(*ast.IndexExpr)
			if !ok || !isFieldIndex(idx, md.Recv, f.Name) {
				continue
			}
			if registryKeyIsParam(idx.Index, params) {
				if id, ok := reader.UnwrapParen(a.Rhs[0]).(*ast.Ident); ok && params[id.Name] {
					if typ := reader.ParamType(md, id.Name); typ != nil {
						if _, isFunc := reader.UnwrapParen(typ).(*ast.FuncType); isFunc {
							seenPut = true
						} else if k := sg.KindOf(typ, md.From, 0); k == reader.KindObject || k == reader.KindInterface {
							seenPut = true
						}
					}
				}
			}
		}
		if seenPut {
			puts = append(puts, registryPut{method: md.Name, From: md.From, Line: md.Line})
		}
		if g, ok := registryGetter(sg, md, f, params); ok {
			getters = append(getters, g)
		}
	}
	return puts, getters
}

// registryGetter answers whether a method hands a kept thing back by a parameter key, without writing.
func registryGetter(sg *sign, md *reader.MethodInfo, f reader.FieldInfo, params map[string]bool) (registryGet, bool) {
	// a getter that writes the map makes a missing entry: a cache, not a registry
	for _, st := range reader.FlattenStmts(md.Decl.Body) {
		a, ok := st.(*ast.AssignStmt)
		if !ok {
			continue
		}
		for _, lhs := range a.Lhs {
			if idx, ok := reader.UnwrapParen(lhs).(*ast.IndexExpr); ok {
				if isFieldIndex(idx, md.Recv, f.Name) {
					return registryGet{}, false
				}
			}
			if sel, ok := reader.UnwrapParen(lhs).(*ast.SelectorExpr); ok {
				if id, is := sel.X.(*ast.Ident); is && id.Name == md.Recv && sel.Sel.Name == f.Name {
					return registryGet{}, false
				}
			}
		}
	}
	// a direct return of the entry, or a comma-ok local handed back
	locals := map[string]bool{}
	for _, st := range reader.FlattenStmts(md.Decl.Body) {
		switch x := st.(type) {
		case *ast.AssignStmt:
			if len(x.Lhs) == 2 && len(x.Rhs) == 1 {
				if idx, ok := reader.UnwrapParen(x.Rhs[0]).(*ast.IndexExpr); ok && isFieldIndex(idx, md.Recv, f.Name) {
					if id, is := reader.UnwrapParen(idx.Index).(*ast.Ident); is && params[id.Name] {
						if id0, is := reader.UnwrapParen(x.Lhs[0]).(*ast.Ident); is {
							locals[id0.Name] = true
						}
					}
				}
			}
		case *ast.ReturnStmt:
			for _, res := range x.Results {
				if idx, ok := reader.UnwrapParen(res).(*ast.IndexExpr); ok && isFieldIndex(idx, md.Recv, f.Name) {
					if id, is := reader.UnwrapParen(idx.Index).(*ast.Ident); is && params[id.Name] {
						return registryGet{method: md.Name, From: md.From, Line: sg.S.Line(x.Pos())}, true
					}
					continue
				}
				if id, is := reader.UnwrapParen(res).(*ast.Ident); is && locals[id.Name] {
					return registryGet{method: md.Name, From: md.From, Line: sg.S.Line(x.Pos())}, true
				}
			}
		}
	}
	return registryGet{}, false
}

// isFieldIndex says an expression is `recv.field[...]`.
func isFieldIndex(e ast.Expr, recv, field string) bool {
	idx, ok := reader.UnwrapParen(e).(*ast.IndexExpr)
	if !ok {
		return false
	}
	sel, ok := reader.UnwrapParen(idx.X).(*ast.SelectorExpr)
	if !ok {
		return false
	}
	id, ok := sel.X.(*ast.Ident)
	return ok && id.Name == recv && sel.Sel.Name == field
}

// registryKeyIsParam says a put's key is a parameter itself: the key comes from the
// caller, in the put as in the get, not from the kept thing.
func registryKeyIsParam(key ast.Expr, params map[string]bool) bool {
	id, ok := reader.UnwrapParen(key).(*ast.Ident)
	return ok && params[id.Name]
}

// isStringKey says a map key type is string or a named string type.
func isStringKey(e ast.Expr, from *reader.Source, sg *sign) bool {
	e = reader.UnwrapParen(e)
	if id, ok := e.(*ast.Ident); ok {
		if id.Name == "string" {
			return true
		}
		if one := sg.S.TypeOf(id.Name, from); one != nil {
			if inner, ok := one.Spec.Type.(*ast.Ident); ok && inner.Name == "string" {
				return true
			}
		}
	}
	return false
}

type row struct {
	record string
	kind   string
	name   string
	file   string
	line   int
	parts  []string
}

type sign struct {
	*reader.Facts
	rows []row
}

// New makes the sign of this pattern.
func New() reader.Sign { return &sign{} }

func (sg *sign) Read(f *reader.Facts) {
	sg.Facts = f
	sg.rows = nil
	sg.collect()
}

func (sg *sign) Join(f *reader.Facts) {
	for _, one := range sg.rows {
		reader.AddGroup(one.record, one.kind, one.name, one.file, one.line, one.parts)
	}
}

func (sg *sign) add(record, kind, name, file string, line int, parts []string) {
	sg.rows = append(sg.rows, row{record: record, kind: kind, name: name, file: file, line: line, parts: parts})
}
