package main

import (
	"go/ast"
	"sort"
)

func init() { goSigns = append(goSigns, findDomainModel) }

// Domain Model: three or more structs keep the data of the project together with its rules.
// GORM says so itself: the struct has gorm.Model inside, or the project gives the struct to
// AutoMigrate of a gorm.DB. The import of gorm.io/gorm must resolve in the file that says so.

func gormModel(sg *signFinder, t *typeInfo) bool {
	st, ok := t.spec.Type.(*ast.StructType)
	if !ok {
		return false
	}
	for _, field := range st.Fields.List {
		typ := unwrapParen(field.Type)
		if star, ok := typ.(*ast.StarExpr); ok {
			typ = unwrapParen(star.X)
		}
		sel, ok := typ.(*ast.SelectorExpr)
		if !ok || sel.Sel.Name != "Model" {
			continue
		}
		id, ok := sel.X.(*ast.Ident)
		if !ok {
			continue
		}
		if t.from.imports[id.Name] == "gorm.io/gorm" {
			return true
		}
	}
	return false
}

func autoMigrateType(sg *signFinder, e ast.Expr, from *source) *typeInfo {
	e = unwrapParen(e)
	switch x := e.(type) {
	case *ast.UnaryExpr:
		return autoMigrateType(sg, x.X, from)
	case *ast.CompositeLit:
		return sg.typeInfoOf(x.Type, from)
	case *ast.CallExpr:
		if id, ok := x.Fun.(*ast.Ident); ok && id.Name == "new" && len(x.Args) == 1 {
			return sg.typeInfoOf(x.Args[0], from)
		}
	}
	return nil
}

func findDomainModel(sg *signFinder) {
	rows := map[*typeInfo]int{} // the line of the struct that says it
	for _, t := range sg.structs {
		if gormModel(sg, t) {
			rows[t] = sg.s.line(t.spec.Pos())
		}
	}
	for _, from := range sg.s.sources {
		hasGorm := false
		for _, path := range from.imports {
			if path == "gorm.io/gorm" {
				hasGorm = true
				break
			}
		}
		if !hasGorm {
			continue
		}
		ast.Inspect(from.tree, func(n ast.Node) bool {
			call, ok := n.(*ast.CallExpr)
			if !ok {
				return true
			}
			sel, ok := call.Fun.(*ast.SelectorExpr)
			if !ok || sel.Sel.Name != "AutoMigrate" {
				return true
			}
			for _, arg := range call.Args {
				if t := autoMigrateType(sg, arg, from); t != nil && sg.byName[t.name] == t {
					if _, seen := rows[t]; !seen {
						rows[t] = sg.s.line(t.spec.Pos())
					}
				}
			}
			return true
		})
	}
	if len(rows) < 3 {
		return
	}
	type row struct {
		t    *typeInfo
		line int
	}
	list := make([]row, 0, len(rows))
	for t, line := range rows {
		list = append(list, row{t: t, line: line})
	}
	sort.Slice(list, func(i, j int) bool {
		if list[i].t.from.rel != list[j].t.from.rel {
			return list[i].t.from.rel < list[j].t.from.rel
		}
		if list[i].line != list[j].line {
			return list[i].line < list[j].line
		}
		return list[i].t.name < list[j].t.name
	})
	parts := make([]string, 0, len(list))
	for _, one := range list {
		parts = append(parts, one.t.name)
	}
	first := list[0]
	addGroup(first.t.name, "domain_model", "gorm.Model", first.t.from.rel, first.line, parts)
}
