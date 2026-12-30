package strategy

import (
	"go/ast"

	"lekalo14/analyzer/golang/reader"
)

type tableInfo struct {
	Name  string
	Vi    *reader.VarInfo
	Parts []string
}

type site struct {
	From *reader.Source
	Line int
}

type sign struct {
	*reader.Facts
	first map[*tableInfo]*site
}

// New makes the sign of this pattern.
func New() reader.Sign { return &sign{} }

func (sg *sign) Read(f *reader.Facts) {
	sg.Facts = f

	tables := map[string]*tableInfo{}
	for _, vi := range sg.VarList {
		cl, ok := reader.UnwrapParen(vi.Value).(*ast.CompositeLit)
		if !ok {
			continue
		}
		typ := cl.Type
		if typ == nil {
			typ = vi.Typ
		}
		if typ == nil {
			continue
		}
		var values []ast.Expr
		switch reader.UnwrapParen(typ).(type) {
		case *ast.MapType:
			for _, elt := range cl.Elts {
				kv, ok := elt.(*ast.KeyValueExpr)
				if !ok {
					values = nil
					break
				}
				values = append(values, kv.Value)
			}
		case *ast.ArrayType:
			values = append(values, cl.Elts...)
		default:
			continue
		}
		if len(values) == 0 {
			continue
		}
		valid := true
		var parts []string
		for _, one := range values {
			if _, ok := reader.UnwrapParen(one).(*ast.FuncLit); ok {
				continue
			}
			name := sg.ResolveFuncValue(one, vi.From)
			if name == "" {
				valid = false
				break
			}
			parts = append(parts, name)
		}
		if !valid {
			continue
		}
		parts = reader.UniqueSorted(parts)
		if len(parts) < 3 {
			continue
		}
		tables[vi.From.Module+"."+vi.Name] = &tableInfo{Name: vi.From.Module + "." + vi.Name, Vi: vi, Parts: parts}
	}
	sg.first = map[*tableInfo]*site{}
	record := func(t *tableInfo, from *reader.Source, line int) {
		if t == nil {
			return
		}
		if _, ok := sg.first[t]; !ok {
			sg.first[t] = &site{From: from, Line: line}
		}
	}
	for _, b := range sg.Bodies {
		if b.Decl.Body == nil {
			continue
		}
		aliases := map[string]*tableInfo{}
		ast.Inspect(b.Decl.Body, func(n ast.Node) bool {
			switch x := n.(type) {
			case *ast.AssignStmt:
				if len(x.Lhs) == len(x.Rhs) {
					for i, lhs := range x.Lhs {
						id, ok := lhs.(*ast.Ident)
						if !ok {
							continue
						}
						var t *tableInfo
						if idx, ok := reader.UnwrapParen(x.Rhs[i]).(*ast.IndexExpr); ok && !isConstantKey(idx.Index) {
							t = sg.ResolveTable(idx.X, b.From, tables)
						}
						if t != nil {
							aliases[id.Name] = t
						} else {
							delete(aliases, id.Name)
						}
					}
				} else if len(x.Rhs) == 1 && len(x.Lhs) > 0 {
					if id, ok := x.Lhs[0].(*ast.Ident); ok {
						var t *tableInfo
						if idx, ok := reader.UnwrapParen(x.Rhs[0]).(*ast.IndexExpr); ok && !isConstantKey(idx.Index) {
							t = sg.ResolveTable(idx.X, b.From, tables)
						}
						if t != nil {
							aliases[id.Name] = t
						} else {
							delete(aliases, id.Name)
						}
					}
				}
			case *ast.ValueSpec:
				for i, name := range x.Names {
					var t *tableInfo
					if len(x.Values) == len(x.Names) {
						if idx, ok := reader.UnwrapParen(x.Values[i]).(*ast.IndexExpr); ok && !isConstantKey(idx.Index) {
							t = sg.ResolveTable(idx.X, b.From, tables)
						}
					} else if len(x.Values) == 1 && len(x.Names) > 1 && i == 0 {
						if idx, ok := reader.UnwrapParen(x.Values[0]).(*ast.IndexExpr); ok && !isConstantKey(idx.Index) {
							t = sg.ResolveTable(idx.X, b.From, tables)
						}
					}
					if t != nil {
						aliases[name.Name] = t
					} else {
						delete(aliases, name.Name)
					}
				}
			case *ast.CallExpr:
				if idx, ok := reader.UnwrapParen(x.Fun).(*ast.IndexExpr); ok {
					if !isConstantKey(idx.Index) {
						record(sg.ResolveTable(idx.X, b.From, tables), b.From, sg.S.Line(x.Pos()))
					}
				} else if id, ok := reader.UnwrapParen(x.Fun).(*ast.Ident); ok {
					record(aliases[id.Name], b.From, sg.S.Line(x.Pos()))
				}
			}
			return true
		})
	}

}

func (sg *sign) Join(f *reader.Facts) {
	for t, at := range sg.first {
		rec := sg.S.Records[at.From.Module]
		if rec == nil {
			continue
		}
		reader.AddGroup(rec.Name, "strategy", t.Name, at.From.Rel, at.Line, t.Parts)
	}

}

func (sg *sign) ResolveFuncValue(e ast.Expr, from *reader.Source) string {
	e = reader.UnwrapParen(e)
	switch t := e.(type) {
	case *ast.Ident:
		if fn := sg.FuncsByDir[from.Dir+"\x00"+t.Name]; fn != nil {
			return fn.Name
		}
	case *ast.SelectorExpr:
		id, ok := t.X.(*ast.Ident)
		if !ok {
			return ""
		}
		p, ok := from.Imports[id.Name]
		if !ok {
			return ""
		}
		dir, local := sg.S.LocalDir(p)
		if !local {
			return ""
		}
		if fn := sg.FuncsByDir[dir+"\x00"+t.Sel.Name]; fn != nil {
			return fn.Name
		}
	}
	return ""
}

func (sg *sign) ResolveTable(e ast.Expr, from *reader.Source, tables map[string]*tableInfo) *tableInfo {
	e = reader.UnwrapParen(e)
	switch t := e.(type) {
	case *ast.Ident:
		vi := sg.LookupVar(from, t.Name)
		if vi == nil {
			return nil
		}
		return tables[vi.From.Module+"."+vi.Name]
	case *ast.SelectorExpr:
		id, ok := t.X.(*ast.Ident)
		if !ok {
			return nil
		}
		p, ok := from.Imports[id.Name]
		if !ok {
			return nil
		}
		dir, local := sg.S.LocalDir(p)
		if !local {
			return nil
		}
		vi := sg.Vars[dir+"\x00"+t.Sel.Name]
		if vi == nil {
			return nil
		}
		return tables[vi.From.Module+"."+vi.Name]
	}
	return nil
}

func isConstantKey(e ast.Expr) bool {
	e = reader.UnwrapParen(e)
	if _, ok := e.(*ast.BasicLit); ok {
		return true
	}
	if id, ok := e.(*ast.Ident); ok {
		return id.Name == "true" || id.Name == "false" || id.Name == "nil"
	}
	return false
}
