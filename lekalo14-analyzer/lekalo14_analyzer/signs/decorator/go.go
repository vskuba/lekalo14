package decorator

import (
	"go/ast"
	"go/token"
	"lekalo14/analyzer/golang/reader"
	"sort"
)

type sign struct {
	*reader.Facts
	wrappers   []reader.WrapRow
	middleware map[string][]*reader.FuncInfo
}

// New makes the sign of this pattern.
func New() reader.Sign { return &sign{} }

func (sg *sign) Read(f *reader.Facts) {
	sg.Facts = f
	for _, row := range f.WrapRows() {
		if row.Behavior == reader.WrapPasses {
			sg.wrappers = append(sg.wrappers, row)
		}
	}
	sg.middleware = map[string][]*reader.FuncInfo{}
	for _, b := range sg.Bodies {
		if b.Decl.Recv != nil || b.Decl.Body == nil {
			continue
		}
		if reader.CountFields(b.Decl.Type.Params) != 1 || reader.CountFields(b.Decl.Type.Results) != 1 {
			continue
		}
		param := firstFieldName(b.Decl.Type.Params)
		if param == "" {
			continue
		}
		pt := sg.TypeName(b.Decl.Type.Params.List[0].Type, b.From)
		rt := sg.TypeName(b.Decl.Type.Results.List[0].Type, b.From)
		if pt == "" || pt != rt {
			continue
		}
		if !sg.ReturnsFuncCalling(b.Decl, param) {
			continue
		}
		sg.middleware[pt] = append(sg.middleware[pt], &reader.FuncInfo{Name: b.FullName, Short: b.Short, Decl: b.Decl, From: b.From, Line: b.Line})
	}
}

func (sg *sign) Join(f *reader.Facts) {
	groups := map[*reader.TypeInfo][]reader.WrapRow{}
	for _, row := range sg.wrappers {
		groups[row.Iface] = append(groups[row.Iface], row)
	}
	for it, rows := range groups {
		sort.Slice(rows, func(i, j int) bool { return rows[i].StructType.Name < rows[j].StructType.Name })
		parts := make([]string, 0, len(rows))
		for _, row := range rows {
			parts = append(parts, row.StructType.Name)
		}
		first := rows[0]
		reader.AddGroup(first.StructType.Name, "decorator", it.Name, first.File, first.Line, parts)
	}
	for typ, list := range sg.middleware {
		if len(list) < 3 {
			continue
		}
		sort.Slice(list, func(i, j int) bool { return list[i].Name < list[j].Name })
		parts := make([]string, 0, len(list))
		for _, fn := range list {
			parts = append(parts, fn.Name)
		}
		first := list[0]
		rec := sg.S.Records[first.From.Module]
		if rec == nil {
			continue
		}
		reader.AddGroup(rec.Name, "decorator", typ, first.From.Rel, first.Line, parts)
	}
}

func (sg *sign) CallsParam(body *ast.BlockStmt, param string) bool {
	if body == nil {
		return false
	}
	found := false
	ast.Inspect(body, func(n ast.Node) bool {
		call, ok := n.(*ast.CallExpr)
		if !ok {
			return true
		}
		switch f := call.Fun.(type) {
		case *ast.Ident:
			if f.Name == param {
				found = true
			}
		case *ast.SelectorExpr:
			if id, ok := f.X.(*ast.Ident); ok && id.Name == param {
				found = true
			}
		}
		return !found
	})
	return found
}

func (sg *sign) ParamAssigned(body *ast.BlockStmt, param string) bool {
	found := false
	ast.Inspect(body, func(n ast.Node) bool {
		if found {
			return false
		}
		switch x := n.(type) {
		case *ast.FuncLit:
			return false
		case *ast.AssignStmt:
			for _, lhs := range x.Lhs {
				if id, ok := lhs.(*ast.Ident); ok && id.Name == param {
					found = true
					return false
				}
			}
		case *ast.ValueSpec:
			for _, name := range x.Names {
				if name.Name == param {
					found = true
					return false
				}
			}
		}
		return true
	})
	return found
}

func funcLitOf(e ast.Expr) *ast.FuncLit {
	e = reader.UnwrapParen(e)
	if fl, ok := e.(*ast.FuncLit); ok {
		return fl
	}
	if call, ok := e.(*ast.CallExpr); ok && len(call.Args) == 1 {
		if fl, ok := reader.UnwrapParen(call.Args[0]).(*ast.FuncLit); ok {
			return fl
		}
	}
	return nil
}

func (sg *sign) FuncLitCallsParam(fl *ast.FuncLit, param string) bool {
	if fl == nil {
		return false
	}
	if fl.Type.Params != nil {
		for _, p := range fl.Type.Params.List {
			for _, n := range p.Names {
				if n.Name == param {
					return false
				}
			}
		}
	}
	shadow := false
	ast.Inspect(fl.Body, func(n ast.Node) bool {
		if shadow {
			return false
		}
		switch x := n.(type) {
		case *ast.AssignStmt:
			if x.Tok == token.DEFINE {
				for _, lhs := range x.Lhs {
					if id, ok := lhs.(*ast.Ident); ok && id.Name == param {
						shadow = true
						return false
					}
				}
			}
		case *ast.ValueSpec:
			for _, name := range x.Names {
				if name.Name == param {
					shadow = true
					return false
				}
			}
		}
		return true
	})
	if shadow {
		return false
	}
	return sg.CallsParam(fl.Body, param)
}

func (sg *sign) ExprReturnsFuncCalling(e ast.Expr, param string, funcs map[string]*ast.FuncLit) bool {
	e = reader.UnwrapParen(e)
	switch x := e.(type) {
	case *ast.FuncLit:
		return sg.FuncLitCallsParam(x, param)
	case *ast.Ident:
		if fl := funcs[x.Name]; fl != nil {
			return sg.FuncLitCallsParam(fl, param)
		}
	case *ast.CallExpr:
		for _, arg := range x.Args {
			if sg.ExprReturnsFuncCalling(arg, param, funcs) {
				return true
			}
		}
	}
	return false
}

func (sg *sign) ReturnsFuncCalling(decl *ast.FuncDecl, param string) bool {
	if sg.ParamAssigned(decl.Body, param) {
		return false
	}
	funcs := map[string]*ast.FuncLit{}
	ast.Inspect(decl.Body, func(n ast.Node) bool {
		switch x := n.(type) {
		case *ast.AssignStmt:
			if len(x.Lhs) == len(x.Rhs) {
				for i, lhs := range x.Lhs {
					id, ok := lhs.(*ast.Ident)
					if !ok {
						continue
					}
					if fl := funcLitOf(x.Rhs[i]); fl != nil {
						funcs[id.Name] = fl
					} else {
						delete(funcs, id.Name)
					}
				}
			} else if len(x.Rhs) == 1 && len(x.Lhs) > 0 {
				fl := funcLitOf(x.Rhs[0])
				for _, lhs := range x.Lhs {
					id, ok := lhs.(*ast.Ident)
					if !ok {
						continue
					}
					if fl != nil {
						funcs[id.Name] = fl
					} else {
						delete(funcs, id.Name)
					}
				}
			}
		case *ast.ValueSpec:
			for i, name := range x.Names {
				var fl *ast.FuncLit
				if len(x.Values) == len(x.Names) {
					fl = funcLitOf(x.Values[i])
				} else if len(x.Values) == 1 && len(x.Names) > 1 && i == 0 {
					fl = funcLitOf(x.Values[0])
				}
				if fl != nil {
					funcs[name.Name] = fl
				} else {
					delete(funcs, name.Name)
				}
			}
		}
		return true
	})
	found := false
	ast.Inspect(decl.Body, func(n ast.Node) bool {
		ret, ok := n.(*ast.ReturnStmt)
		if !ok {
			return true
		}
		for _, res := range ret.Results {
			if sg.ExprReturnsFuncCalling(res, param, funcs) {
				found = true
				return false
			}
		}
		return !found
	})
	return found
}

func (sg *sign) TypeName(e ast.Expr, from *reader.Source) string {
	if t := sg.TypeInfoOf(e, from); t != nil {
		return t.Name
	}
	if sel, ok := reader.UnwrapParen(e).(*ast.SelectorExpr); ok {
		if id, ok := sel.X.(*ast.Ident); ok {
			if p, ok := from.Imports[id.Name]; ok {
				return p + "." + sel.Sel.Name
			}
		}
	}
	return sg.S.TypeText(e, from)
}

func firstFieldName(f *ast.FieldList) string {
	if f == nil || len(f.List) == 0 {
		return ""
	}
	if len(f.List[0].Names) > 0 {
		return f.List[0].Names[0].Name
	}
	return ""
}
