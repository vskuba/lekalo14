package lazyload

import (
	"go/ast"
	"go/token"
	"lekalo14/analyzer/golang/reader"
)

// Lazy load: a method checks its own field is empty, makes a value, keeps it in the field
// and returns the field; with the field full it returns the same field, throwing no error,
// and takes no key from the caller. A sync.Once that fills the field once counts the same.

func (sg *sign) collect() {
	for _, t := range sg.Structs {
		if sg.S.Records[t.Name] == nil {
			continue
		}
		for _, f := range promotedFields(sg, t) {
			if !lazyFieldKind(sg, f) {
				continue
			}
			for i := range sg.Methods[t] {
				md := &sg.Methods[t][i]
				if md.Decl.Body == nil || !sg.IsPointerRecv(md) {
					continue
				}
				if lazyLoadField(sg, md, f) {
					sg.add(t.Name, "lazy_load", t.Name, md.From.Rel, md.Line, []string{t.Name})
					break
				}
			}
		}
	}
}

func lazyLoadField(sg *sign, md *reader.MethodInfo, f reader.FieldInfo) bool {
	// no caller key: no parameters, or only a context
	if md.Decl.Type.Params != nil {
		for _, p := range md.Decl.Type.Params.List {
			if sg.ExprText(p.Type) != "context.Context" {
				return false
			}
		}
	}
	// one answer only: the field itself, no error thrown
	results := funcResults(md.Decl)
	if len(results) != 1 {
		return false
	}
	if sg.TypeInfoOf(results[0], md.From) != sg.TypeInfoOf(f.Typ, md.From) {
		return false
	}
	// the method checks the field, makes a value, keeps it, and returns the field
	checked := false
	made := false
	for _, st := range reader.FlattenStmts(md.Decl.Body) {
		switch x := st.(type) {
		case *ast.IfStmt:
			if b, ok := reader.UnwrapParen(x.Cond).(*ast.BinaryExpr); ok {
				if one, is := reader.IsNilCheck(b); is {
					if sel, ok := reader.UnwrapParen(one).(*ast.SelectorExpr); ok {
						if id, ok := reader.UnwrapParen(sel.X).(*ast.Ident); ok && id.Name == md.Recv && sel.Sel.Name == f.Name {
							checked = true
						}
					}
				}
			}
		case *ast.AssignStmt:
			if len(x.Lhs) == 1 && len(x.Rhs) == 1 {
				if sel, ok := reader.UnwrapParen(x.Lhs[0]).(*ast.SelectorExpr); ok {
					if id, ok := reader.UnwrapParen(sel.X).(*ast.Ident); ok && id.Name == md.Recv && sel.Sel.Name == f.Name {
						if lazyMadeExpr(x.Rhs[0]) {
							made = true
						}
					}
				}
			}
		}
	}
	once := hasSyncOnce(sg, md, f)
	if !made && !once {
		return false
	}
	// the last return hands the field back, not a local or a fresh value
	var last *ast.ReturnStmt
	for _, st := range reader.FlattenStmts(md.Decl.Body) {
		if r, ok := st.(*ast.ReturnStmt); ok {
			last = r
		}
	}
	if last == nil || len(last.Results) != 1 {
		return false
	}
	if sel, ok := reader.UnwrapParen(last.Results[0]).(*ast.SelectorExpr); ok {
		if id, ok := reader.UnwrapParen(sel.X).(*ast.Ident); ok && id.Name == md.Recv && sel.Sel.Name == f.Name {
			return checked || once
		}
	}
	return false
}

// lazyFieldKind says the made thing is a pointer or an interface. A value type — text,
// numbers, times, a position, a slice or a map of them — is plain data, however many
// accessor methods it carries.
func lazyFieldKind(sg *sign, f reader.FieldInfo) bool {
	switch reader.UnwrapParen(f.Typ).(type) {
	case *ast.StarExpr:
		return true
	case *ast.InterfaceType:
		return true
	case *ast.Ident, *ast.SelectorExpr:
		one := sg.TypeInfoOf(f.Typ, f.From)
		if one == nil {
			return false
		}
		_, isIface := one.Spec.Type.(*ast.InterfaceType)
		return isIface
	}
	return false
}

// promotedFields lists a type's own fields plus the fields of embedded local structs.
func promotedFields(sg *sign, t *reader.TypeInfo) []reader.FieldInfo {
	seen := map[string]bool{}
	var out []reader.FieldInfo
	var walk func(one *reader.TypeInfo, depth int)
	walk = func(one *reader.TypeInfo, depth int) {
		if depth > 3 {
			return
		}
		for _, f := range sg.Fields[one] {
			if f.Embedded {
				if f.Info != nil {
					walk(f.Info, depth+1)
				}
				continue
			}
			if seen[f.Name] {
				continue
			}
			seen[f.Name] = true
			out = append(out, f)
		}
	}
	walk(t, 0)
	return out
}

// hasSyncOnce says a sync.Once of the class fills the field inside Do.
func hasSyncOnce(sg *sign, md *reader.MethodInfo, f reader.FieldInfo) bool {
	for _, st := range reader.FlattenStmts(md.Decl.Body) {
		call, ok := st.(*ast.ExprStmt)
		if !ok {
			continue
		}
		c, ok := call.X.(*ast.CallExpr)
		if !ok || len(c.Args) != 1 {
			continue
		}
		sel, ok := reader.UnwrapParen(c.Fun).(*ast.SelectorExpr)
		if !ok || sel.Sel.Name != "Do" {
			continue
		}
		base, ok := reader.UnwrapParen(sel.X).(*ast.SelectorExpr)
		if !ok {
			continue
		}
		if id, ok := reader.UnwrapParen(base.X).(*ast.Ident); !ok || id.Name != md.Recv {
			continue
		}
		fl, ok := c.Args[0].(*ast.FuncLit)
		if !ok {
			continue
		}
		for _, f2 := range promotedFields(sg, md.Owner) {
			if f2.Name == base.Sel.Name && f2.Embedded == false && sg.IsSyncOnceExpr(f2.Typ, f2.From) {
				// the closure must fill the field
				for _, inner := range reader.FlattenStmts(fl.Body) {
					if a, ok := inner.(*ast.AssignStmt); ok && len(a.Rhs) == 1 {
						for _, lhs := range a.Lhs {
							if s2, ok := reader.UnwrapParen(lhs).(*ast.SelectorExpr); ok {
								if id2, ok := reader.UnwrapParen(s2.X).(*ast.Ident); ok && id2.Name == md.Recv && s2.Sel.Name == f.Name {
									return true
								}
							}
						}
					}
				}
			}
		}
	}
	return false
}

// lazyMadeExpr says an expression makes a fresh value: a literal, a constructor call, or a pointer to one.
func lazyMadeExpr(e ast.Expr) bool {
	switch x := reader.UnwrapParen(e).(type) {
	case *ast.CompositeLit:
		return true
	case *ast.CallExpr:
		if id, ok := reader.UnwrapParen(x.Fun).(*ast.Ident); ok && id.Name == "new" {
			return true
		}
		return true
	case *ast.UnaryExpr:
		if x.Op == token.AND {
			return lazyMadeExpr(x.X)
		}
	}
	return false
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

// funcResults lists the types a function gives back.
func funcResults(decl *ast.FuncDecl) []ast.Expr {
	var out []ast.Expr
	if decl.Type.Results == nil {
		return out
	}
	for _, r := range decl.Type.Results.List {
		n := len(r.Names)
		if n == 0 {
			n = 1
		}
		for i := 0; i < n; i++ {
			out = append(out, r.Type)
		}
	}
	return out
}
