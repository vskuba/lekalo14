package main

import (
	"go/ast"
)

func init() { goSigns = append(goSigns, findRegistry) }

// Registry: a type keeps a map of objects or functions under string names; one method puts its
// own parameter in under a name that is a parameter or read from the kept thing, another method
// hands the kept thing back by its parameter as the key, without making a missing entry. A map
// of data, of ints, or filled only by a constructor, is a table, not a registry.

func findRegistry(sg *signFinder) {
	for _, t := range sg.structs {
		if sg.s.records[t.name] == nil {
			continue
		}
		for _, f := range sg.fields[t] {
			if f.embedded {
				continue
			}
			key, val, ok := mapOf(f.typ)
			if !ok || !isStringKey(key, f.from, sg) {
				continue
			}
			switch sg.kindOf(val, f.from, 0) {
			case kindObject, kindInterface, kindFunc:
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
			parts := []string{t.name}
			if iface := sg.interfaceOf(val, f.from); iface != nil {
				parts = append(parts, sg.belowTypes(iface)...)
			}
			addGroup(t.name, "registry", t.name, getters[0].from.rel, getters[0].line, parts)
			break
		}
	}
}

// registryVisible says a method is exported or is called from a method of another type.
func registryVisible(sg *signFinder, t *typeInfo, name string) bool {
	if name != "" && name[0] >= 'A' && name[0] <= 'Z' {
		return true
	}
	for _, u := range sg.structs {
		if u == t || u.from == nil || t.from == nil || u.from.dir != t.from.dir {
			continue
		}
		for i := range sg.methods[u] {
			md := &sg.methods[u][i]
			if md.decl.Body == nil {
				continue
			}
			found := false
			ast.Inspect(md.decl.Body, func(n ast.Node) bool {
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
	from   *source
	line   int
}

type registryGet struct {
	method string
	from   *source
	line   int
}

func registryFacts(sg *signFinder, t *typeInfo, f fieldInfo) ([]registryPut, []registryGet) {
	var puts []registryPut
	var getters []registryGet
	for i := range sg.methods[t] {
		md := &sg.methods[t][i]
		if md.decl.Body == nil || md.recv == "" {
			continue
		}
		params := paramsOf(md.decl)
		seenPut := false
		for _, st := range flattenStmts(md.decl.Body) {
			a, ok := st.(*ast.AssignStmt)
			if !ok {
				continue
			}
			if len(a.Lhs) != 1 || len(a.Rhs) != 1 {
				continue
			}
			idx, ok := unwrapParen(a.Lhs[0]).(*ast.IndexExpr)
			if !ok || !isFieldIndex(idx, md.recv, f.name) {
				continue
			}
			if registryKeyIsParam(idx.Index, params) {
				if id, ok := unwrapParen(a.Rhs[0]).(*ast.Ident); ok && params[id.Name] {
					if typ := paramType(md, id.Name); typ != nil {
						if _, isFunc := unwrapParen(typ).(*ast.FuncType); isFunc {
							seenPut = true
						} else if k := sg.kindOf(typ, md.from, 0); k == kindObject || k == kindInterface {
							seenPut = true
						}
					}
				}
			}
		}
		if seenPut {
			puts = append(puts, registryPut{method: md.name, from: md.from, line: md.line})
		}
		if g, ok := registryGetter(sg, md, f, params); ok {
			getters = append(getters, g)
		}
	}
	return puts, getters
}

// registryGetter answers whether a method hands a kept thing back by a parameter key, without writing.
func registryGetter(sg *signFinder, md *methodInfo, f fieldInfo, params map[string]bool) (registryGet, bool) {
	// a getter that writes the map makes a missing entry: a cache, not a registry
	for _, st := range flattenStmts(md.decl.Body) {
		a, ok := st.(*ast.AssignStmt)
		if !ok {
			continue
		}
		for _, lhs := range a.Lhs {
			if idx, ok := unwrapParen(lhs).(*ast.IndexExpr); ok {
				if isFieldIndex(idx, md.recv, f.name) {
					return registryGet{}, false
				}
			}
			if sel, ok := unwrapParen(lhs).(*ast.SelectorExpr); ok {
				if id, is := sel.X.(*ast.Ident); is && id.Name == md.recv && sel.Sel.Name == f.name {
					return registryGet{}, false
				}
			}
		}
	}
	// a direct return of the entry, or a comma-ok local handed back
	locals := map[string]bool{}
	for _, st := range flattenStmts(md.decl.Body) {
		switch x := st.(type) {
		case *ast.AssignStmt:
			if len(x.Lhs) == 2 && len(x.Rhs) == 1 {
				if idx, ok := unwrapParen(x.Rhs[0]).(*ast.IndexExpr); ok && isFieldIndex(idx, md.recv, f.name) {
					if id, is := unwrapParen(idx.Index).(*ast.Ident); is && params[id.Name] {
						if id0, is := unwrapParen(x.Lhs[0]).(*ast.Ident); is {
							locals[id0.Name] = true
						}
					}
				}
			}
		case *ast.ReturnStmt:
			for _, res := range x.Results {
				if idx, ok := unwrapParen(res).(*ast.IndexExpr); ok && isFieldIndex(idx, md.recv, f.name) {
					if id, is := unwrapParen(idx.Index).(*ast.Ident); is && params[id.Name] {
						return registryGet{method: md.name, from: md.from, line: sg.s.line(x.Pos())}, true
					}
					continue
				}
				if id, is := unwrapParen(res).(*ast.Ident); is && locals[id.Name] {
					return registryGet{method: md.name, from: md.from, line: sg.s.line(x.Pos())}, true
				}
			}
		}
	}
	return registryGet{}, false
}

// isFieldIndex says an expression is `recv.field[...]`.
func isFieldIndex(e ast.Expr, recv, field string) bool {
	idx, ok := unwrapParen(e).(*ast.IndexExpr)
	if !ok {
		return false
	}
	sel, ok := unwrapParen(idx.X).(*ast.SelectorExpr)
	if !ok {
		return false
	}
	id, ok := sel.X.(*ast.Ident)
	return ok && id.Name == recv && sel.Sel.Name == field
}

// registryKeyIsParam says a put's key is a parameter itself: the key comes from the
// caller, in the put as in the get, not from the kept thing.
func registryKeyIsParam(key ast.Expr, params map[string]bool) bool {
	id, ok := unwrapParen(key).(*ast.Ident)
	return ok && params[id.Name]
}

// isStringKey says a map key type is string or a named string type.
func isStringKey(e ast.Expr, from *source, sg *signFinder) bool {
	e = unwrapParen(e)
	if id, ok := e.(*ast.Ident); ok {
		if id.Name == "string" {
			return true
		}
		if one := sg.s.typeOf(id.Name, from); one != nil {
			if inner, ok := one.spec.Type.(*ast.Ident); ok && inner.Name == "string" {
				return true
			}
		}
	}
	return false
}

// flattenStmts lists every statement of a body, in file order, including nested blocks.
func flattenStmts(body *ast.BlockStmt) []ast.Stmt {
	var out []ast.Stmt
	var walk func(list []ast.Stmt)
	walk = func(list []ast.Stmt) {
		for _, st := range list {
			out = append(out, st)
			switch x := st.(type) {
			case *ast.BlockStmt:
				walk(x.List)
			case *ast.IfStmt:
				if x.Init != nil {
					walk([]ast.Stmt{x.Init})
				}
				walk(x.Body.List)
				if blk, ok := x.Else.(*ast.BlockStmt); ok {
					walk(blk.List)
				} else if x.Else != nil {
					walk([]ast.Stmt{x.Else})
				}
			case *ast.ForStmt:
				if x.Init != nil {
					walk([]ast.Stmt{x.Init})
				}
				walk(x.Body.List)
			case *ast.RangeStmt:
				walk(x.Body.List)
			case *ast.SwitchStmt:
				if x.Body != nil {
					for _, c := range x.Body.List {
						if cc, ok := c.(*ast.CaseClause); ok {
							walk(cc.Body)
						}
					}
				}
			case *ast.TypeSwitchStmt:
				if x.Body != nil {
					for _, c := range x.Body.List {
						if cc, ok := c.(*ast.CaseClause); ok {
							walk(cc.Body)
						}
					}
				}
			case *ast.SelectStmt:
				for _, cl := range x.Body.List {
					if cc, ok := cl.(*ast.CommClause); ok {
						walk(cc.Body)
					}
				}
			case *ast.LabeledStmt:
				walk([]ast.Stmt{x.Stmt})
			}
		}
	}
	walk(body.List)
	return out
}
