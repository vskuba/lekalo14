package singleton

import (
	"go/ast"

	"lekalo14/analyzer/golang/reader"
)

type hit struct {
	v    *reader.VarInfo
	From *reader.Source
	Line int
}

type sign struct {
	*reader.Facts
	hits []hit
}

// New makes the sign of this pattern.
func New() reader.Sign { return &sign{} }

func (sg *sign) Read(f *reader.Facts) {
	sg.Facts = f

	sg.hits = nil
	for _, b := range sg.Bodies {
		if b.Decl.Body == nil {
			continue
		}
		ast.Inspect(b.Decl.Body, func(n ast.Node) bool {
			call, ok := n.(*ast.CallExpr)
			if !ok {
				return true
			}
			sel, ok := call.Fun.(*ast.SelectorExpr)
			if !ok || sel.Sel.Name != "Do" || len(call.Args) != 1 {
				return true
			}
			id, ok := sel.X.(*ast.Ident)
			if !ok {
				return true
			}
			once := sg.LookupVar(b.From, id.Name)
			if once == nil || !sg.IsSyncOnceVar(once) {
				return true
			}
			fl, ok := call.Args[0].(*ast.FuncLit)
			if !ok {
				return true
			}
			ast.Inspect(fl.Body, func(x ast.Node) bool {
				a, ok := x.(*ast.AssignStmt)
				if !ok {
					return true
				}
				for _, lhs := range a.Lhs {
					vid, ok := lhs.(*ast.Ident)
					if !ok {
						continue
					}
					v := sg.LookupVar(b.From, vid.Name)
					if v == nil || v == once {
						continue
					}
					sg.hits = append(sg.hits, hit{v: v, From: b.From, Line: sg.S.Line(a.Pos())})
				}
				return true
			})
			return true
		})
	}
}

func (sg *sign) Join(f *reader.Facts) {
	madeBy := map[*reader.VarInfo]hit{}
	var order []*reader.VarInfo
	for _, h := range sg.hits {
		if _, ok := madeBy[h.v]; !ok {
			madeBy[h.v] = h
			order = append(order, h.v)
		}
	}
	for _, v := range order {
		var givers []*reader.BodyRef
		for _, b := range sg.Bodies {
			if b.Decl.Body == nil || b.From.Dir != v.From.Dir {
				continue
			}
			if sg.ReturnsVar(b, v) {
				givers = append(givers, b)
			}
		}
		if len(givers) != 1 {
			continue
		}
		h := madeBy[v]
		if t := sg.TypeInfoOf(v.Typ, v.From); t != nil && !reader.IsInterface(t) && sg.S.Records[t.Name] != nil {
			reader.AddGroup(t.Name, "singleton", t.Name, h.From.Rel, h.Line, []string{t.Name})
			continue
		}
		giver := givers[0]
		name := giver.FullName
		reader.AddGroup(sg.BodyRecordName(giver), "singleton", name, h.From.Rel, h.Line, []string{name})
	}

}

func (sg *sign) IsSyncOnceVar(v *reader.VarInfo) bool {
	if v.Typ != nil {
		return sg.IsSyncOnceExpr(v.Typ, v.From)
	}
	return v.Value != nil && sg.IsSyncOnceExpr(v.Value, v.From)
}

func (sg *sign) ReturnsVar(b *reader.BodyRef, v *reader.VarInfo) bool {
	found := false
	ast.Inspect(b.Decl.Body, func(n ast.Node) bool {
		if _, ok := n.(*ast.FuncLit); ok {
			return false
		}
		ret, ok := n.(*ast.ReturnStmt)
		if !ok {
			return true
		}
		for _, res := range ret.Results {
			ast.Inspect(res, func(x ast.Node) bool {
				if id, ok := x.(*ast.Ident); ok {
					if got := sg.LookupVar(b.From, id.Name); got == v {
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
