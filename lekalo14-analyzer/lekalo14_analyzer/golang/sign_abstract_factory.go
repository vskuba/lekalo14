package main

import (
	"go/ast"
	"go/token"
	"sort"
)

func init() { goSigns = append(goSigns, findAbstractFactory) }

// Abstract factory: a contract whose every method makes an object, in two or more kinds,
// answered by two or more classes, each making its own concrete classes, disjoint from the others.

func findAbstractFactory(sg *signFinder) {
	for _, it := range sg.ifaces {
		methods := sg.ifaceMethods(it)
		if len(methods) == 0 {
			continue
		}
		// every contract method must make an object, in two or more kinds
		kinds := map[string]bool{}
		// the methods of the interface itself, with their answer types
		spec := it.spec
		iface, ok := spec.Type.(*ast.InterfaceType)
		if !ok {
			continue
		}
		valid := true
		for _, field := range iface.Methods.List {
			ft, ok := field.Type.(*ast.FuncType)
			if !ok || ft.Results == nil || len(ft.Results.List) == 0 {
				valid = false
				break
			}
			switch sg.kindOf(ft.Results.List[0].Type, it.from, 0) {
			case kindObject, kindInterface:
			default:
				valid = false
			}
			if !valid {
				break
			}
			kinds[sg.s.typeText(ft.Results.List[0].Type, it.from)] = true
		}
		if !valid || len(kinds) < 2 {
			continue
		}
		// two or more classes answer the contract, each with its own concrete classes
		type maker struct {
			typ   *typeInfo
			goods map[string]bool
			file  string
			line  int
		}
		var makers []maker
		for _, t := range sg.structs {
			r := sg.s.records[t.name]
			if r == nil || !has(r.Impl, it.name) {
				continue
			}
			goods := map[string]bool{}
			file, line := "", 0
			for i := range sg.methods[t] {
				md := &sg.methods[t][i]
				if md.decl.Body == nil || !methods[md.name] {
					continue
				}
				if product, ok := factoryProduct(sg, md); ok {
					goods[product] = true
					if file == "" {
						file, line = md.from.rel, md.line
					}
				}
			}
			if len(goods) < 2 {
				continue
			}
			makers = append(makers, maker{typ: t, goods: goods, file: file, line: line})
		}
		if len(makers) < 2 {
			continue
		}
		// the sets of concrete classes must be disjoint between makers
		used := map[string]bool{}
		disjoint := true
		for _, m := range makers {
			for g := range m.goods {
				if used[g] {
					disjoint = false
				}
				used[g] = true
			}
		}
		if !disjoint {
			continue
		}
		sort.Slice(makers, func(i, j int) bool { return makers[i].typ.name < makers[j].typ.name })
		parts := make([]string, 0, len(makers))
		for _, m := range makers {
			parts = append(parts, m.typ.name)
		}
		first := makers[0]
		addGroup(first.typ.name, "abstract_factory", it.name, first.file, first.line, parts)
	}
}

// factoryProduct names the concrete class a contract method returns by making it itself.
func factoryProduct(sg *signFinder, md *methodInfo) (string, bool) {
	for _, st := range flattenStmts(md.decl.Body) {
		ret, ok := st.(*ast.ReturnStmt)
		if !ok {
			continue
		}
		for _, res := range ret.Results {
			e := unwrapParen(res)
			if un, ok := e.(*ast.UnaryExpr); ok && un.Op == token.AND {
				e = unwrapParen(un.X)
			}
			cl, ok := e.(*ast.CompositeLit)
			if !ok {
				continue
			}
			if one := sg.typeInfoOf(cl.Type, md.from); one != nil && sg.isStruct(one) {
				return one.name, true
			}
		}
	}
	return "", false
}
