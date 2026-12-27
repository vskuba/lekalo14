package main

import (
	"go/ast"
)

func init() { goSigns = append(goSigns, findIdentityMap) }

// Identity map: a method looks a kept thing up by a key taken from its parameter, or through
// one conversion; on a miss it loads the thing from another field of the class, keeps it under
// the same key, and returns it. A map that only gives what was put in is a registry.

func findIdentityMap(sg *signFinder) {
	for _, t := range sg.structs {
		if sg.s.records[t.name] == nil {
			continue
		}
		for _, f := range sg.fields[t] {
			if f.embedded {
				continue
			}
			_, val, ok := mapOf(f.typ)
			if !ok {
				continue
			}
			switch sg.kindOf(val, f.from, 0) {
			case kindObject, kindInterface:
			default:
				continue
			}
			for i := range sg.methods[t] {
				md := &sg.methods[t][i]
				if md.decl.Body == nil || !sg.isPointerRecv(md) {
					continue
				}
				if identityMapMethod(sg, md, f) {
					addGroup(t.name, "identity_map", t.name, md.from.rel, md.line, []string{t.name})
					break
				}
			}
		}
	}
}

func identityMapMethod(sg *signFinder, md *methodInfo, f fieldInfo) bool {
	params := paramsOf(md.decl)
	// key aliases: a local holding a key through one conversion of a parameter
	keyAliases := map[string]string{}
	for _, st := range flattenStmts(md.decl.Body) {
		a, ok := st.(*ast.AssignStmt)
		if !ok || len(a.Lhs) != 1 || len(a.Rhs) != 1 {
			continue
		}
		if id, ok := unwrapParen(a.Lhs[0]).(*ast.Ident); ok {
			if key, ok := identityKey(sg, []ast.Expr{a.Rhs[0]}, params); ok {
				keyAliases[id.Name] = key
			}
		}
	}
	// a load: a call on another field of the class, handed a key from a parameter
	loads := map[string]string{} // local name -> key text
	for _, st := range flattenStmts(md.decl.Body) {
		a, ok := st.(*ast.AssignStmt)
		if !ok || len(a.Lhs) < 1 || len(a.Rhs) != 1 {
			continue
		}
		call, ok := unwrapParen(a.Rhs[0]).(*ast.CallExpr)
		if !ok {
			continue
		}
		sel, ok := unwrapParen(call.Fun).(*ast.SelectorExpr)
		if !ok {
			continue
		}
		base, ok := unwrapParen(sel.X).(*ast.SelectorExpr)
		if !ok {
			continue
		}
		if id, ok := unwrapParen(base.X).(*ast.Ident); !ok || id.Name != md.recv || base.Sel.Name == f.name {
			continue
		}
		if key, ok := identityKey(sg, call.Args, params); ok {
			if id, ok := unwrapParen(a.Lhs[0]).(*ast.Ident); ok {
				loads[id.Name] = key
			}
		}
	}
	if len(loads) == 0 {
		return false
	}
	// a store: the loaded local kept under the same key
	stores := map[string]bool{}
	for _, st := range flattenStmts(md.decl.Body) {
		a, ok := st.(*ast.AssignStmt)
		if !ok || len(a.Lhs) != 1 || len(a.Rhs) != 1 {
			continue
		}
		idx, ok := unwrapParen(a.Lhs[0]).(*ast.IndexExpr)
		if !ok || !isFieldIndex(idx, md.recv, f.name) {
			continue
		}
		if id, ok := unwrapParen(a.Rhs[0]).(*ast.Ident); ok {
			if key, ok := loads[id.Name]; ok && sg.exprText(idx.Index) == key {
				stores[key] = true
			}
		}
	}
	if len(stores) == 0 {
		return false
	}
	// a lookup of the same key, and a return of the loaded local
	lookup := false
	returns := false
	for _, st := range flattenStmts(md.decl.Body) {
		switch x := st.(type) {
		case *ast.ReturnStmt:
			for _, res := range x.Results {
				if id, ok := unwrapParen(res).(*ast.Ident); ok && loads[id.Name] != "" {
					returns = true
				}
			}
		}
	}
	ast.Inspect(md.decl.Body, func(n ast.Node) bool {
		idx, ok := n.(*ast.IndexExpr)
		if !ok || !isFieldIndex(idx, md.recv, f.name) {
			return true
		}
		key := sg.exprText(idx.Index)
		if alias, ok := keyAliases[key]; ok {
			key = alias
		}
		if stores[key] {
			lookup = true
		}
		return true
	})
	return lookup && returns
}

// identityKey names the key text of a call argument that comes from a parameter, or through
// one conversion.
func identityKey(sg *signFinder, args []ast.Expr, params map[string]bool) (string, bool) {
	for _, arg := range args {
		switch x := unwrapParen(arg).(type) {
		case *ast.Ident:
			if params[x.Name] {
				return x.Name, true
			}
		case *ast.CallExpr:
			if len(x.Args) == 1 {
				if id, ok := unwrapParen(x.Args[0]).(*ast.Ident); ok && params[id.Name] {
					return sg.exprText(x), true
				}
			}
		}
	}
	return "", false
}
