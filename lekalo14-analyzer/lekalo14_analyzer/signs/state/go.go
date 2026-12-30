package state

import (
	"go/ast"

	"lekalo14/analyzer/golang/reader"
)

type row struct {
	record string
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

	for _, it := range sg.Ifaces {
		var impls []*reader.TypeInfo
		implSet := map[*reader.TypeInfo]bool{}
		for _, t := range sg.Structs {
			r := sg.S.Records[t.Name]
			if r == nil {
				continue
			}
			for _, one := range r.Impl {
				if one == it.Name {
					impls = append(impls, t)
					implSet[t] = true
					break
				}
			}
		}
		if len(impls) < 3 {
			continue
		}
		type ctxField struct {
			Ctx   *reader.TypeInfo
			Field string
		}
		var contexts []ctxField
		for _, c := range sg.Structs {
			for _, f := range sg.Fields[c] {
				if f.Direct == it {
					contexts = append(contexts, ctxField{Ctx: c, Field: f.Name})
				}
			}
		}
		if len(contexts) == 0 {
			continue
		}
		for _, cf := range contexts {
			setters := map[*reader.TypeInfo]bool{}
			assigned := map[*reader.TypeInfo]bool{}
			var firstFrom *reader.Source
			firstLine := 0
			for _, b := range sg.Bodies {
				if b.Decl.Body == nil || b.RecvType == nil || !implSet[b.RecvType] {
					continue
				}
				env := sg.EnvOf(b)
				ast.Inspect(b.Decl.Body, func(n ast.Node) bool {
					a, ok := n.(*ast.AssignStmt)
					if !ok || len(a.Lhs) != len(a.Rhs) {
						return true
					}
					for i, lhs := range a.Lhs {
						sel, ok := lhs.(*ast.SelectorExpr)
						if !ok || sel.Sel.Name != cf.Field {
							continue
						}
						if sg.InferType(sel.X, env, b.From) != cf.Ctx {
							continue
						}
						val := sg.InferType(a.Rhs[i], env, b.From)
						if val == nil || !implSet[val] {
							continue
						}
						setters[b.RecvType] = true
						assigned[val] = true
						if firstLine == 0 {
							firstFrom = b.From
							firstLine = sg.S.Line(a.Pos())
						}
					}
					return true
				})
			}
			if len(setters) < 3 || len(assigned) < 2 {
				continue
			}
			parts := make([]string, 0, len(impls))
			for _, t := range impls {
				parts = append(parts, t.Name)
			}
			rec := sg.S.Records[cf.Ctx.Name]
			if rec == nil {
				rec = sg.S.Records[it.Name]
			}
			if rec == nil {
				continue
			}
			sg.rows = append(sg.rows, row{record: rec.Name, name: it.Name, file: firstFrom.Rel, line: firstLine, parts: parts})
		}
	}

	for _, t := range sg.S.Types {
		ft, ok := t.Spec.Type.(*ast.FuncType)
		if !ok {
			continue
		}
		if reader.CountFields(ft.Params) != 1 || reader.CountFields(ft.Results) != 1 {
			continue
		}
		ptr, ok := reader.UnwrapParen(ft.Params.List[0].Type).(*ast.StarExpr)
		if !ok {
			continue
		}
		context := sg.TypeInfoOf(ptr.X, t.From)
		if context == nil {
			continue
		}
		res, ok := reader.UnwrapParen(ft.Results.List[0].Type).(*ast.Ident)
		if !ok || res.Name != t.Spec.Name.Name {
			continue
		}
		var fns []*reader.BodyRef
		for _, b := range sg.Bodies {
			if b.Decl.Recv != nil || b.From.Dir != t.From.Dir {
				continue
			}
			if reader.CountFields(b.Decl.Type.Params) != 1 || reader.CountFields(b.Decl.Type.Results) != 1 {
				continue
			}
			p, ok := reader.UnwrapParen(b.Decl.Type.Params.List[0].Type).(*ast.StarExpr)
			if !ok {
				continue
			}
			if sg.S.TypeText(p.X, b.From) != sg.S.TypeText(ptr.X, t.From) {
				continue
			}
			if sg.S.TypeText(b.Decl.Type.Results.List[0].Type, b.From) != sg.S.TypeText(ft.Results.List[0].Type, t.From) {
				continue
			}
			fns = append(fns, b)
		}
		if len(fns) < 3 {
			continue
		}
		parts := make([]string, 0, len(fns))
		for _, b := range fns {
			parts = append(parts, b.FullName)
		}
		sg.rows = append(sg.rows, row{record: t.Name, name: t.Name, file: t.From.Rel, line: sg.S.Line(t.Spec.Pos()), parts: parts})
	}

}

func (sg *sign) Join(f *reader.Facts) {
	for _, one := range sg.rows {
		reader.AddGroup(one.record, "state", one.name, one.file, one.line, one.parts)
	}
}
