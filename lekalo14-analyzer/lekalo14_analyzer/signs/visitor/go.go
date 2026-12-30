package visitor

import (
	"go/ast"
	"go/token"
	"strings"

	"lekalo14/analyzer/golang/reader"
)

type row struct {
	recv *reader.TypeInfo
	file string
	line int
}

type sign struct {
	*reader.Facts
	found map[*reader.TypeInfo]bool
	rows  []row
}

// New makes the sign of this pattern.
func New() reader.Sign { return &sign{} }

func (sg *sign) Read(f *reader.Facts) {
	sg.Facts = f
	sg.found = map[*reader.TypeInfo]bool{}

	for _, b := range sg.Bodies {
		if b.Decl.Body == nil || b.RecvType == nil || b.RecvName == "" || !sg.IsStruct(b.RecvType) {
			continue
		}
		params := map[string]bool{}
		if b.Decl.Type.Params != nil {
			for _, p := range b.Decl.Type.Params.List {
				for _, n := range p.Names {
					params[n.Name] = true
				}
			}
		}
		if len(params) == 0 {
			continue
		}
		ast.Inspect(b.Decl.Body, func(n ast.Node) bool {
			call, ok := n.(*ast.CallExpr)
			if !ok || len(call.Args) == 0 {
				return true
			}
			sel, ok := call.Fun.(*ast.SelectorExpr)
			if !ok {
				return true
			}
			name := sel.Sel.Name
			if !(strings.HasPrefix(name, "Visit") || strings.HasPrefix(name, "visit")) || len(name) < 5 {
				return true
			}
			id, ok := sel.X.(*ast.Ident)
			if !ok || !params[id.Name] {
				return true
			}
			arg := reader.UnwrapParen(call.Args[0])
			if un, ok := arg.(*ast.UnaryExpr); ok && un.Op == token.AND {
				arg = reader.UnwrapParen(un.X)
			}
			self, ok := arg.(*ast.Ident)
			if !ok || self.Name != b.RecvName {
				return true
			}
			if !sg.found[b.RecvType] {
				sg.found[b.RecvType] = true
				sg.rows = append(sg.rows, row{recv: b.RecvType, file: b.From.Rel, line: sg.S.Line(call.Pos())})
			}
			return false
		})
	}
}

func (sg *sign) Join(f *reader.Facts) {
	for _, one := range sg.rows {
		reader.AddGroup(one.recv.Name, "visitor", one.recv.Name, one.file, one.line, []string{one.recv.Name})
	}
}

func (sg *sign) IsStruct(t *reader.TypeInfo) bool {
	if t == nil {
		return false
	}
	_, ok := t.Spec.Type.(*ast.StructType)
	return ok
}
