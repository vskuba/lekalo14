package main

import (
	"go/ast"
	"go/token"
)

func init() { goSigns = append(goSigns, findLazyLoad) }

// Lazy load: a method checks its own field is empty, makes a value, keeps it in the field
// and returns the field; with the field full it returns the same field, throwing no error,
// and takes no key from the caller. A sync.Once that fills the field once counts the same.

func findLazyLoad(sg *signFinder) {
	for _, t := range sg.structs {
		if sg.s.records[t.name] == nil {
			continue
		}
		for _, f := range promotedFields(sg, t) {
			if !lazyFieldKind(sg, f) {
				continue
			}
			for i := range sg.methods[t] {
				md := &sg.methods[t][i]
				if md.decl.Body == nil || !sg.isPointerRecv(md) {
					continue
				}
				if lazyLoadField(sg, md, f) {
					addGroup(t.name, "lazy_load", t.name, md.from.rel, md.line, []string{t.name})
					break
				}
			}
		}
	}
}

func lazyLoadField(sg *signFinder, md *methodInfo, f fieldInfo) bool {
	// no caller key: no parameters, or only a context
	if md.decl.Type.Params != nil {
		for _, p := range md.decl.Type.Params.List {
			if sg.exprText(p.Type) != "context.Context" {
				return false
			}
		}
	}
	// one answer only: the field itself, no error thrown
	results := funcResults(md.decl)
	if len(results) != 1 {
		return false
	}
	if sg.typeInfoOf(results[0], md.from) != sg.typeInfoOf(f.typ, md.from) {
		return false
	}
	// the method checks the field, makes a value, keeps it, and returns the field
	checked := false
	made := false
	for _, st := range flattenStmts(md.decl.Body) {
		switch x := st.(type) {
		case *ast.IfStmt:
			if b, ok := unwrapParen(x.Cond).(*ast.BinaryExpr); ok {
				if one, is := isNilCheck(b); is {
					if sel, ok := unwrapParen(one).(*ast.SelectorExpr); ok {
						if id, ok := unwrapParen(sel.X).(*ast.Ident); ok && id.Name == md.recv && sel.Sel.Name == f.name {
							checked = true
						}
					}
				}
			}
		case *ast.AssignStmt:
			if len(x.Lhs) == 1 && len(x.Rhs) == 1 {
				if sel, ok := unwrapParen(x.Lhs[0]).(*ast.SelectorExpr); ok {
					if id, ok := unwrapParen(sel.X).(*ast.Ident); ok && id.Name == md.recv && sel.Sel.Name == f.name {
						if lazyMadeExpr(x.Rhs[0]) {
							made = true
						}
					}
				}
			}
		}
	}
	once := sg.hasSyncOnce(md, f)
	if !made && !once {
		return false
	}
	// the last return hands the field back, not a local or a fresh value
	var last *ast.ReturnStmt
	for _, st := range flattenStmts(md.decl.Body) {
		if r, ok := st.(*ast.ReturnStmt); ok {
			last = r
		}
	}
	if last == nil || len(last.Results) != 1 {
		return false
	}
	if sel, ok := unwrapParen(last.Results[0]).(*ast.SelectorExpr); ok {
		if id, ok := unwrapParen(sel.X).(*ast.Ident); ok && id.Name == md.recv && sel.Sel.Name == f.name {
			return checked || once
		}
	}
	return false
}

// lazyFieldKind says the made thing is a pointer or an interface. A value type — text,
// numbers, times, a position, a slice or a map of them — is plain data, however many
// accessor methods it carries.
func lazyFieldKind(sg *signFinder, f fieldInfo) bool {
	switch unwrapParen(f.typ).(type) {
	case *ast.StarExpr:
		return true
	case *ast.InterfaceType:
		return true
	case *ast.Ident, *ast.SelectorExpr:
		one := sg.typeInfoOf(f.typ, f.from)
		if one == nil {
			return false
		}
		_, isIface := one.spec.Type.(*ast.InterfaceType)
		return isIface
	}
	return false
}

// promotedFields lists a type's own fields plus the fields of embedded local structs.
func promotedFields(sg *signFinder, t *typeInfo) []fieldInfo {
	seen := map[string]bool{}
	var out []fieldInfo
	var walk func(one *typeInfo, depth int)
	walk = func(one *typeInfo, depth int) {
		if depth > 3 {
			return
		}
		for _, f := range sg.fields[one] {
			if f.embedded {
				if f.info != nil {
					walk(f.info, depth+1)
				}
				continue
			}
			if seen[f.name] {
				continue
			}
			seen[f.name] = true
			out = append(out, f)
		}
	}
	walk(t, 0)
	return out
}

// hasSyncOnce says a sync.Once of the class fills the field inside Do.
func (sg *signFinder) hasSyncOnce(md *methodInfo, f fieldInfo) bool {
	for _, st := range flattenStmts(md.decl.Body) {
		call, ok := st.(*ast.ExprStmt)
		if !ok {
			continue
		}
		c, ok := call.X.(*ast.CallExpr)
		if !ok || len(c.Args) != 1 {
			continue
		}
		sel, ok := unwrapParen(c.Fun).(*ast.SelectorExpr)
		if !ok || sel.Sel.Name != "Do" {
			continue
		}
		base, ok := unwrapParen(sel.X).(*ast.SelectorExpr)
		if !ok {
			continue
		}
		if id, ok := unwrapParen(base.X).(*ast.Ident); !ok || id.Name != md.recv {
			continue
		}
		fl, ok := c.Args[0].(*ast.FuncLit)
		if !ok {
			continue
		}
		for _, f2 := range promotedFields(sg, md.owner) {
			if f2.name == base.Sel.Name && f2.embedded == false && sg.isSyncOnceExpr(f2.typ, f2.from) {
				// the closure must fill the field
				for _, inner := range flattenStmts(fl.Body) {
					if a, ok := inner.(*ast.AssignStmt); ok && len(a.Rhs) == 1 {
						for _, lhs := range a.Lhs {
							if s2, ok := unwrapParen(lhs).(*ast.SelectorExpr); ok {
								if id2, ok := unwrapParen(s2.X).(*ast.Ident); ok && id2.Name == md.recv && s2.Sel.Name == f.name {
									return true
								}
							}
						}
					}
				}
			}
		}
	}
	return false
}

// lazyMadeExpr says an expression makes a fresh value: a literal, a constructor call, or a pointer to one.
func lazyMadeExpr(e ast.Expr) bool {
	switch x := unwrapParen(e).(type) {
	case *ast.CompositeLit:
		return true
	case *ast.CallExpr:
		if id, ok := unwrapParen(x.Fun).(*ast.Ident); ok && id.Name == "new" {
			return true
		}
		return true
	case *ast.UnaryExpr:
		if x.Op == token.AND {
			return lazyMadeExpr(x.X)
		}
	}
	return false
}
