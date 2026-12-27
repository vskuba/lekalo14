package main

import (
	"go/ast"
)

func init() { goSigns = append(goSigns, findCommand) }

// Command: a contract with one method, answered by two or more classes with fields of their
// own; an invoker keeps them in a list, a map or a channel and runs them all, or keeps one in
// a field set by a method and runs it in a parameterless method. Picking one by key or name
// is a lookup, not a command.

func findCommand(sg *signFinder) {
	for _, it := range sg.ifaces {
		methods := sg.ifaceMethods(it)
		if len(methods) != 1 {
			continue
		}
		if commandStdlibSignature(it) {
			continue // io.Closer, error, fmt.Stringer: a contract of the standard library, not a command
		}
		var runName string
		for name := range methods {
			runName = name
		}
		// two or more classes answer it, each with a field of its own
		var impls []*typeInfo
		for _, t := range sg.structs {
			r := sg.s.records[t.name]
			if r == nil || !has(r.Impl, it.name) {
				continue
			}
			own := false
			for _, f := range sg.fields[t] {
				if !f.embedded {
					own = true
				}
			}
			md := sg.methodByName(t, runName)
			if !own || md == nil || md.decl.Body == nil {
				continue
			}
			impls = append(impls, t)
		}
		if len(impls) < 2 {
			continue
		}
		// an invoker keeps them and runs them all, or keeps one and runs it
		for _, inv := range sg.structs {
			if sg.s.records[inv.name] == nil {
				continue
			}
			if at, ok := commandInvoker(sg, inv, it, runName); ok {
				parts := make([]string, 0, len(impls))
				for _, one := range impls {
					parts = append(parts, one.name)
				}
				addGroup(inv.name, "command", it.name, at.from.rel, at.line, parts)
				break
			}
		}
	}
}

// commandStdlibSignature says the one method is a standard library contract: Close, Error, String.
func commandStdlibSignature(it *typeInfo) bool {
	iface, ok := it.spec.Type.(*ast.InterfaceType)
	if !ok {
		return false
	}
	for _, field := range iface.Methods.List {
		ft, ok := field.Type.(*ast.FuncType)
		if !ok {
			return false
		}
		for _, name := range field.Names {
			switch name.Name {
			case "Close":
				return ft.Results != nil && len(ft.Results.List) == 1 && sgExprIs(ft.Results.List[0].Type, "error")
			case "Error", "String":
				return ft.Results != nil && len(ft.Results.List) == 1 && sgExprIs(ft.Results.List[0].Type, "string")
			}
		}
	}
	return false
}

func sgExprIs(e ast.Expr, want string) bool {
	id, ok := unwrapParen(e).(*ast.Ident)
	return ok && id.Name == want
}

type commandSite struct {
	from *source
	line int
}

// commandInvoker answers whether a type keeps commands of the contract and runs them.
func commandInvoker(sg *signFinder, inv *typeInfo, it *typeInfo, runName string) (commandSite, bool) {
	for _, f := range sg.fields[inv] {
		if f.embedded {
			continue
		}
		switch unwrapParen(f.typ).(type) {
		case *ast.ArrayType, *ast.MapType, *ast.ChanType:
			if !commandKeptType(sg, f, it) {
				continue
			}
			puts := false
			for i := range sg.methods[inv] {
				md := &sg.methods[inv][i]
				if md.decl.Body != nil && md.recv != "" && commandPuts(sg, md, f) {
					puts = true
				}
			}
			if !puts {
				continue
			}
			for i := range sg.methods[inv] {
				md := &sg.methods[inv][i]
				if md.decl.Body != nil && md.recv != "" && commandRunsAll(sg, md, f, runName) {
					return commandSite{md.from, sg.s.line(md.decl.Pos())}, true
				}
			}
		default:
			if !commandKeptType(sg, f, it) {
				continue
			}
			set, run := false, false
			var runMd *methodInfo
			for i := range sg.methods[inv] {
				md := &sg.methods[inv][i]
				if md.decl.Body == nil || md.recv == "" {
					continue
				}
				if !set && commandSets(sg, md, f) {
					set = true
				}
				if countFields(md.decl.Type.Params) == 0 && commandCallsField(md, f, runName) {
					run, runMd = true, md
				}
			}
			if set && run {
				return commandSite{runMd.from, sg.s.line(runMd.decl.Pos())}, true
			}
		}
	}
	return commandSite{}, false
}

// commandKeptType says a field keeps objects of the contract.
func commandKeptType(sg *signFinder, f fieldInfo, it *typeInfo) bool {
	typ := unwrapParen(f.typ)
	switch x := typ.(type) {
	case *ast.ArrayType:
		if x.Len != nil {
			return false
		}
		return sg.typeInfoOf(x.Elt, f.from) == it
	case *ast.MapType:
		return sg.typeInfoOf(x.Value, f.from) == it
	case *ast.ChanType:
		return sg.typeInfoOf(x.Value, f.from) == it
	default:
		return sg.typeInfoOf(typ, f.from) == it
	}
}

// commandPuts says a method puts a parameter into the kept list, map or channel.
func commandPuts(sg *signFinder, md *methodInfo, f fieldInfo) bool {
	params := paramsOf(md.decl)
	for _, st := range flattenStmts(md.decl.Body) {
		switch x := st.(type) {
		case *ast.AssignStmt:
			if len(x.Lhs) != 1 || len(x.Rhs) != 1 {
				continue
			}
			if idx, ok := unwrapParen(x.Lhs[0]).(*ast.IndexExpr); ok && isFieldIndex(idx, md.recv, f.name) {
				if id, ok := unwrapParen(x.Rhs[0]).(*ast.Ident); ok && params[id.Name] {
					return true
				}
			}
			if call, ok := unwrapParen(x.Rhs[0]).(*ast.CallExpr); ok {
				if id, ok := unwrapParen(call.Fun).(*ast.Ident); ok && id.Name == "append" && len(call.Args) > 1 {
					if sel, ok := unwrapParen(call.Args[0]).(*ast.SelectorExpr); ok {
						if id, ok := unwrapParen(sel.X).(*ast.Ident); ok && id.Name == md.recv && sel.Sel.Name == f.name {
							for _, arg := range call.Args[1:] {
								if id, ok := unwrapParen(arg).(*ast.Ident); ok && params[id.Name] {
									return true
								}
							}
						}
					}
				}
			}
		case *ast.SendStmt:
			if id, ok := unwrapParen(x.Chan).(*ast.Ident); ok && id.Name == md.recv {
				_ = id
			}
			if sel, ok := unwrapParen(x.Chan).(*ast.SelectorExpr); ok {
				if id, ok := unwrapParen(sel.X).(*ast.Ident); ok && id.Name == md.recv && sel.Sel.Name == f.name {
					if id, ok := unwrapParen(x.Value).(*ast.Ident); ok && params[id.Name] {
						return true
					}
				}
			}
		}
	}
	return false
}

// commandRunsAll says a method runs every kept command: a loop over the list, or taking them
// out one after another.
func commandRunsAll(sg *signFinder, md *methodInfo, f fieldInfo, runName string) bool {
	for _, st := range flattenStmts(md.decl.Body) {
		switch x := st.(type) {
		case *ast.RangeStmt:
			if idx, ok := unwrapParen(x.X).(*ast.IndexExpr); ok && isFieldIndex(idx, md.recv, f.name) {
				// a map of lists would walk one entry: not all of them
				continue
			}
			if sel, ok := unwrapParen(x.X).(*ast.SelectorExpr); ok {
				if id, ok := unwrapParen(sel.X).(*ast.Ident); ok && id.Name == md.recv && sel.Sel.Name == f.name {
					if item, ok := x.Value.(*ast.Ident); ok && item.Name != "_" {
						if bareItemCall(x.Body, item.Name, runName) {
							return true
						}
					}
				}
			}
		case *ast.ForStmt:
			// taking them out one after another: a head take and a call on it
			if !forTakesHead(x, md.recv, f.name) {
				continue
			}
			for _, inner := range flattenStmts(x.Body) {
				if es, ok := inner.(*ast.ExprStmt); ok {
					if call, ok := unwrapParen(es.X).(*ast.CallExpr); ok {
						if sel, ok := unwrapParen(call.Fun).(*ast.SelectorExpr); ok && sel.Sel.Name == runName {
							if _, ok := unwrapParen(sel.X).(*ast.Ident); ok {
								return true
							}
						}
					}
				}
			}
		}
	}
	return false
}

// forTakesHead says a for loop takes the head of the kept list: an index take at 0 and a drop
// of the head in the same body.
func forTakesHead(x *ast.ForStmt, recv, field string) bool {
	head := false
	take := false
	for _, inner := range flattenStmts(x.Body) {
		a, ok := inner.(*ast.AssignStmt)
		if !ok || len(a.Rhs) != 1 {
			continue
		}
		if idx, ok := unwrapParen(a.Rhs[0]).(*ast.IndexExpr); ok && isFieldIndex(idx, recv, field) {
			if lit, ok := unwrapParen(idx.Index).(*ast.BasicLit); ok && lit.Value == "0" {
				take = true // the head is taken out
			}
		}
		if sl, ok := unwrapParen(a.Rhs[0]).(*ast.SliceExpr); ok {
			if sel, ok := unwrapParen(sl.X).(*ast.SelectorExpr); ok {
				if id, ok := unwrapParen(sel.X).(*ast.Ident); ok && id.Name == recv && sel.Sel.Name == field {
					if lit, ok := unwrapParen(sl.Low).(*ast.BasicLit); ok && lit.Value == "1" {
						head = true // the head is dropped from the list
					}
				}
			}
		}
	}
	return head && take
}

func bareItemCall(body *ast.BlockStmt, item, runName string) bool {
	for _, st := range flattenStmts(body) {
		es, ok := st.(*ast.ExprStmt)
		if !ok {
			continue
		}
		call, ok := unwrapParen(es.X).(*ast.CallExpr)
		if !ok {
			continue
		}
		sel, ok := unwrapParen(call.Fun).(*ast.SelectorExpr)
		if !ok || sel.Sel.Name != runName {
			continue
		}
		if id, ok := unwrapParen(sel.X).(*ast.Ident); ok && id.Name == item {
			return true
		}
	}
	return false
}

// commandSets says a method sets the single kept command from a parameter.
func commandSets(sg *signFinder, md *methodInfo, f fieldInfo) bool {
	params := paramsOf(md.decl)
	for _, st := range flattenStmts(md.decl.Body) {
		a, ok := st.(*ast.AssignStmt)
		if !ok || len(a.Lhs) != 1 || len(a.Rhs) != 1 {
			continue
		}
		if sel, ok := unwrapParen(a.Lhs[0]).(*ast.SelectorExpr); ok {
			if id, ok := unwrapParen(sel.X).(*ast.Ident); ok && id.Name == md.recv && sel.Sel.Name == f.name {
				if id, ok := unwrapParen(a.Rhs[0]).(*ast.Ident); ok && params[id.Name] {
					return true
				}
			}
		}
	}
	return false
}

// commandCallsField says a method calls the kept command as a bare statement.
func commandCallsField(md *methodInfo, f fieldInfo, runName string) bool {
	for _, st := range flattenStmts(md.decl.Body) {
		es, ok := st.(*ast.ExprStmt)
		if !ok {
			continue
		}
		call, ok := unwrapParen(es.X).(*ast.CallExpr)
		if !ok {
			continue
		}
		sel, ok := unwrapParen(call.Fun).(*ast.SelectorExpr)
		if !ok || sel.Sel.Name != runName {
			continue
		}
		base, ok := unwrapParen(sel.X).(*ast.SelectorExpr)
		if !ok {
			continue
		}
		if id, ok := unwrapParen(base.X).(*ast.Ident); ok && id.Name == md.recv && base.Sel.Name == f.name {
			return true
		}
	}
	return false
}
