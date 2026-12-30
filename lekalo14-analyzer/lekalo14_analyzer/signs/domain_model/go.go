package domainmodel

import (
	"go/ast"
	"lekalo14/analyzer/golang/reader"
	"sort"
)

// Domain Model: three or more structs keep the data of the project together with its rules.
// GORM says so itself: the struct has gorm.Model inside, or the project gives the struct to
// AutoMigrate of a gorm.DB. The import of gorm.io/gorm must resolve in the file that says so.

func autoMigrateType(sg *sign, e ast.Expr, from *reader.Source) *reader.TypeInfo {
	e = reader.UnwrapParen(e)
	switch x := e.(type) {
	case *ast.UnaryExpr:
		return autoMigrateType(sg, x.X, from)
	case *ast.CompositeLit:
		return sg.TypeInfoOf(x.Type, from)
	case *ast.CallExpr:
		if id, ok := x.Fun.(*ast.Ident); ok && id.Name == "new" && len(x.Args) == 1 {
			return sg.TypeInfoOf(x.Args[0], from)
		}
	}
	return nil
}

func (sg *sign) collect() {
	rows := map[*reader.TypeInfo]int{} // the line of the struct that says it
	for _, t := range sg.Structs {
		if reader.GormModel(sg.Facts, t) {
			rows[t] = sg.S.Line(t.Spec.Pos())
		}
	}
	for _, from := range sg.S.Sources {
		hasGorm := false
		for _, path := range from.Imports {
			if path == "gorm.io/gorm" {
				hasGorm = true
				break
			}
		}
		if !hasGorm {
			continue
		}
		ast.Inspect(from.Tree, func(n ast.Node) bool {
			call, ok := n.(*ast.CallExpr)
			if !ok {
				return true
			}
			sel, ok := call.Fun.(*ast.SelectorExpr)
			if !ok || sel.Sel.Name != "AutoMigrate" {
				return true
			}
			for _, arg := range call.Args {
				if t := autoMigrateType(sg, arg, from); t != nil && sg.ByName[t.Name] == t {
					if _, seen := rows[t]; !seen {
						rows[t] = sg.S.Line(t.Spec.Pos())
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
		t    *reader.TypeInfo
		Line int
	}
	list := make([]row, 0, len(rows))
	for t, line := range rows {
		list = append(list, row{t: t, Line: line})
	}
	sort.Slice(list, func(i, j int) bool {
		if list[i].t.From.Rel != list[j].t.From.Rel {
			return list[i].t.From.Rel < list[j].t.From.Rel
		}
		if list[i].Line != list[j].Line {
			return list[i].Line < list[j].Line
		}
		return list[i].t.Name < list[j].t.Name
	})
	parts := make([]string, 0, len(list))
	for _, one := range list {
		parts = append(parts, one.t.Name)
	}
	first := list[0]
	sg.add(first.t.Name, "domain_model", "gorm.Model", first.t.From.Rel, first.Line, parts)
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
