package iterator

import (
	"go/ast"
	"sort"

	"lekalo14/analyzer/golang/reader"
)

type sign struct {
	*reader.Facts
	found map[*reader.TypeInfo]*reader.MethodInfo
}

// New makes the sign of this pattern.
func New() reader.Sign { return &sign{} }

func (sg *sign) Read(f *reader.Facts) {
	sg.Facts = f

	sg.found = map[*reader.TypeInfo]*reader.MethodInfo{}
	for _, t := range sg.AllTypes() {
		if reader.IsInterface(t) {
			continue
		}
		for i := range sg.Methods[t] {
			md := &sg.Methods[t][i]
			if sg.MethodReturnsIterSeq(md) {
				if _, ok := sg.found[t]; !ok {
					sg.found[t] = md
				}
			}
		}
	}
	candidates := map[*reader.TypeInfo]*reader.MethodInfo{}
	values := map[*reader.TypeInfo]map[string]bool{}
	for _, t := range sg.AllTypes() {
		if reader.IsInterface(t) {
			continue
		}
		md := sg.MethodByName(t, "Next")
		if !sg.IsNextMethod(md) {
			continue
		}
		vals := sg.ValueMethods(t)
		if len(vals) == 0 {
			continue
		}
		candidates[t] = md
		values[t] = vals
	}
	for _, b := range sg.Bodies {
		if b.Decl.Body == nil || len(candidates) == 0 {
			continue
		}
		env := sg.EnvOf(b)
		ast.Inspect(b.Decl.Body, func(n ast.Node) bool {
			fs, ok := n.(*ast.ForStmt)
			if !ok {
				return true
			}
			call := sg.NextCall(fs.Cond)
			if call == nil {
				call = sg.NextCallStmt(fs.Post)
			}
			if call == nil {
				return true
			}
			sel := call.Fun.(*ast.SelectorExpr)
			t := sg.InferType(sel.X, env, b.From)
			if t == nil {
				return true
			}
			nextMd, ok := candidates[t]
			if !ok {
				return true
			}
			key := sg.ExprText(sel.X)
			used := false
			ast.Inspect(fs.Body, func(x ast.Node) bool {
				c, ok := x.(*ast.CallExpr)
				if !ok {
					return true
				}
				s, ok := c.Fun.(*ast.SelectorExpr)
				if !ok || !values[t][s.Sel.Name] || sg.ExprText(s.X) != key {
					return true
				}
				used = true
				return false
			})
			if used {
				if _, ok := sg.found[t]; !ok {
					sg.found[t] = nextMd
				}
			}
			return true
		})
	}

}

func (sg *sign) Join(f *reader.Facts) {
	for t, md := range sg.found {
		reader.AddGroup(t.Name, "iterator", t.Name, md.From.Rel, md.Line, []string{t.Name})
	}

}

func (sg *sign) IsNextMethod(md *reader.MethodInfo) bool {
	if md == nil || md.Name != "Next" || md.Decl.Body == nil {
		return false
	}
	if reader.CountFields(md.Decl.Type.Params) != 0 || reader.CountFields(md.Decl.Type.Results) != 1 {
		return false
	}
	if md.Decl.Type.Results == nil || len(md.Decl.Type.Results.List) == 0 {
		return false
	}
	return sg.S.TypeText(md.Decl.Type.Results.List[0].Type, md.From) == "bool"
}

func (sg *sign) IsValueMethod(md *reader.MethodInfo) bool {
	if md == nil || md.Decl.Body == nil || md.Recv == "" {
		return false
	}
	if reader.CountFields(md.Decl.Type.Params) != 0 || reader.CountFields(md.Decl.Type.Results) != 1 {
		return false
	}
	found := false
	ast.Inspect(md.Decl.Body, func(n ast.Node) bool {
		ret, ok := n.(*ast.ReturnStmt)
		if !ok {
			return true
		}
		for _, res := range ret.Results {
			ast.Inspect(res, func(x ast.Node) bool {
				if sel, ok := x.(*ast.SelectorExpr); ok {
					if id, ok := sel.X.(*ast.Ident); ok && id.Name == md.Recv {
						found = true
						return false
					}
				}
				return true
			})
		}
		return !found
	})
	return found
}

func (sg *sign) ValueMethods(t *reader.TypeInfo) map[string]bool {
	out := map[string]bool{}
	for i := range sg.Methods[t] {
		md := &sg.Methods[t][i]
		if md.Name != "Next" && sg.IsValueMethod(md) {
			out[md.Name] = true
		}
	}
	return out
}

func (sg *sign) IsIterSeqType(e ast.Expr, from *reader.Source) bool {
	e = reader.UnwrapParen(e)
	for {
		switch t := e.(type) {
		case *ast.IndexExpr:
			e = reader.UnwrapParen(t.X)
		case *ast.IndexListExpr:
			e = reader.UnwrapParen(t.X)
		default:
			goto done
		}
	}
done:
	sel, ok := e.(*ast.SelectorExpr)
	if !ok || (sel.Sel.Name != "Seq" && sel.Sel.Name != "Seq2") {
		return false
	}
	id, ok := sel.X.(*ast.Ident)
	if !ok {
		return false
	}
	p, ok := from.Imports[id.Name]
	return ok && p == "iter"
}

func (sg *sign) MethodReturnsIterSeq(md *reader.MethodInfo) bool {
	if md == nil || md.Decl.Type.Results == nil {
		return false
	}
	for _, r := range md.Decl.Type.Results.List {
		if sg.IsIterSeqType(r.Type, md.From) {
			return true
		}
	}
	return false
}

func (sg *sign) NextCall(e ast.Expr) *ast.CallExpr {
	if e == nil {
		return nil
	}
	c, ok := reader.UnwrapParen(e).(*ast.CallExpr)
	if !ok {
		return nil
	}
	sel, ok := c.Fun.(*ast.SelectorExpr)
	if !ok || sel.Sel.Name != "Next" {
		return nil
	}
	return c
}

func (sg *sign) NextCallStmt(st ast.Stmt) *ast.CallExpr {
	e, ok := st.(*ast.ExprStmt)
	if !ok {
		return nil
	}
	return sg.NextCall(e.X)
}

func (sg *sign) AllTypes() []*reader.TypeInfo {
	out := make([]*reader.TypeInfo, 0, len(sg.S.Types))
	for _, t := range sg.S.Types {
		out = append(out, t)
	}
	sort.Slice(out, func(i, j int) bool { return out[i].Name < out[j].Name })
	return out
}
