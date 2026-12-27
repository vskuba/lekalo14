package main

import (
	"go/ast"
	"sort"
)

func init() { goSigns = append(goSigns, findAdapter) }

// Adapter: a type answers a contract of this project and keeps exactly one foreign library
// object; at least half of the contract methods it writes pass a parameter to the kept object
// and hand its answer back. A plain value, a stream, a date, a logger or a uuid kept in the
// class is not the adapted object, and a class that also answers the kept object's interface
// forwards it, it does not adapt it.

func findAdapter(sg *signFinder) {
	type row struct {
		structType *typeInfo
		iface      *typeInfo
		file       string
		line       int
	}
	rows := map[*typeInfo][]row{} // by contract
	for _, t := range sg.structs {
		r := sg.s.records[t.name]
		if r == nil {
			continue
		}
		kept := adapterKeptField(sg, t)
		if kept == nil {
			continue
		}
		for _, ifaceName := range r.Impl {
			it := sg.byName[ifaceName]
			if it == nil || !isInterface(it) || len(sg.ifaceMethods(it)) == 0 {
				continue
			}
			// the class must not already answer the kept object's interface
			if keptInfo := sg.typeInfoOf(kept.typ, kept.from); keptInfo != nil && isInterface(keptInfo) {
				if has(r.Impl, keptInfo.name) {
					continue
				}
			}
			contract := sg.ifaceMethods(it)
			forwarded := 0
			total := 0
			firstFile, firstLine := "", 0
			for i := range sg.methods[t] {
				md := &sg.methods[t][i]
				if md.decl.Body == nil || md.recv == "" || !contract[md.name] {
					continue
				}
				total++
				if adapterForwards(md, kept.name) {
					forwarded++
					if firstFile == "" {
						firstFile, firstLine = md.from.rel, sg.s.line(md.decl.Pos())
					}
				}
			}
			if total == 0 || 2*forwarded < total {
				continue
			}
			rows[it] = append(rows[it], row{structType: t, iface: it, file: firstFile, line: firstLine})
		}
	}
	for it, list := range rows {
		sort.Slice(list, func(i, j int) bool { return list[i].structType.name < list[j].structType.name })
		parts := make([]string, 0, len(list))
		for _, one := range list {
			parts = append(parts, one.structType.name)
		}
		first := list[0]
		addGroup(first.structType.name, "adapter", it.name, first.file, first.line, parts)
	}
}

// adapterKeptField names the one foreign library object the class keeps, or nil.
func adapterKeptField(sg *signFinder, t *typeInfo) *fieldInfo {
	var found *fieldInfo
	for i := range sg.fields[t] {
		f := &sg.fields[t][i]
		if f.embedded {
			continue
		}
		typ := unwrapParen(f.typ)
		if star, ok := typ.(*ast.StarExpr); ok {
			typ = unwrapParen(star.X)
		}
		sel, ok := typ.(*ast.SelectorExpr)
		if !ok {
			continue // a local type, a plain type or a container: not a foreign object
		}
		id, ok := sel.X.(*ast.Ident)
		if !ok {
			continue
		}
		p, known := f.from.imports[id.Name]
		if !known {
			continue
		}
		if _, local := sg.s.localDir(p); local {
			continue // an object of this project, not a foreign library
		}
		if isCarrierPath(p) {
			continue // a date, a stream, a logger, an identifier: carried, not adapted
		}
		if sg.kindOf(f.typ, f.from, 0) != kindObject {
			continue
		}
		if found != nil {
			return nil // two foreign objects: no one of them is the adapted one
		}
		found = f
	}
	return found
}

// adapterForwards answers whether a contract method passes a parameter to the kept object
// and returns its answer.
func adapterForwards(md *methodInfo, field string) bool {
	params := paramsOf(md.decl)
	locals := map[string]bool{}
	for _, st := range flattenStmts(md.decl.Body) {
		switch x := st.(type) {
		case *ast.AssignStmt:
			if len(x.Lhs) == 1 && len(x.Rhs) == 1 {
				if id, ok := unwrapParen(x.Lhs[0]).(*ast.Ident); ok {
					if call, ok := unwrapParen(x.Rhs[0]).(*ast.CallExpr); ok && isKeptCall(call, md.recv, field) && callHasParam(call, params) {
						locals[id.Name] = true
					}
				}
			}
		case *ast.ReturnStmt:
			for _, res := range x.Results {
				if call, ok := unwrapParen(res).(*ast.CallExpr); ok && isKeptCall(call, md.recv, field) {
					if callHasParam(call, params) {
						return true
					}
				}
				if id, ok := unwrapParen(res).(*ast.Ident); ok && locals[id.Name] {
					return true
				}
			}
		}
	}
	return false
}

func isKeptCall(call *ast.CallExpr, recv, field string) bool {
	sel, ok := unwrapParen(call.Fun).(*ast.SelectorExpr)
	if !ok {
		return false
	}
	base, ok := unwrapParen(sel.X).(*ast.SelectorExpr)
	if !ok {
		return false
	}
	id, ok := base.X.(*ast.Ident)
	return ok && id.Name == recv && base.Sel.Name == field
}

func callHasParam(call *ast.CallExpr, params map[string]bool) bool {
	found := false
	for _, arg := range call.Args {
		ast.Inspect(arg, func(n ast.Node) bool {
			if found {
				return false
			}
			if id, ok := n.(*ast.Ident); ok && params[id.Name] {
				found = true
				return false
			}
			return true
		})
		if found {
			break
		}
	}
	return found
}
