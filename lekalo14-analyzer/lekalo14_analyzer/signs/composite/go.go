package composite

import (
	"go/ast"
	"sort"

	"lekalo14/analyzer/golang/reader"
)

type row struct {
	Iface      *reader.TypeInfo
	StructType *reader.TypeInfo
	File       string
	Line       int
}

type sign struct {
	*reader.Facts
	rows []row
}

// New makes the sign of this pattern.
func New() reader.Sign { return &sign{} }

func (sg *sign) Read(f *reader.Facts) {
	sg.Facts = f

	for _, t := range sg.Structs {
		r := sg.S.Records[t.Name]
		if r == nil {
			continue
		}
		for _, ifaceName := range r.Impl {
			it := sg.ByName[ifaceName]
			if it == nil || !reader.IsInterface(it) {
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
					seen := false
					for _, old := range sg.rows {
						if old.Iface == it && old.StructType == t {
							seen = true
							break
						}
					}
					if !seen {
						sg.rows = append(sg.rows, row{Iface: it, StructType: t, File: md.From.Rel, Line: md.Line})
					}
					break
				}
			}
		}
	}

}
func (sg *sign) Join(f *reader.Facts) {
	groups := map[*reader.TypeInfo][]row{}
	for _, one := range sg.rows {
		groups[one.Iface] = append(groups[one.Iface], one)
	}
	for it, rows := range groups {
		sort.Slice(rows, func(i, j int) bool { return rows[i].StructType.Name < rows[j].StructType.Name })
		parts := make([]string, 0, len(rows))
		for _, one := range rows {
			parts = append(parts, one.StructType.Name)
		}
		first := rows[0]
		reader.AddGroup(first.StructType.Name, "composite", it.Name, first.File, first.Line, parts)
	}
}
func (sg *sign) BodyCallsOn(body ast.Node, name, method string) bool {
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

func (sg *sign) BodyCallsOnIndex(body ast.Node, recv, field, method string) bool {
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
