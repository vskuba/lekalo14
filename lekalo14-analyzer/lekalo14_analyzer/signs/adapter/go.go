package adapter

import (
	"go/ast"
	"lekalo14/analyzer/golang/reader"
	"sort"
)

// Adapter: a type answers a contract of this project and keeps exactly one foreign library
// object; at least half of the contract methods it writes pass a parameter to the kept object
// and hand its answer back. A plain value, a stream, a date, a logger or a uuid kept in the
// class is not the adapted object, and a class that also answers the kept object's interface
// forwards it, it does not adapt it.

func (sg *sign) collect() {
	type row struct {
		StructType *reader.TypeInfo
		Iface      *reader.TypeInfo
		File       string
		Line       int
	}
	rows := map[*reader.TypeInfo][]row{} // by contract
	for _, t := range sg.Structs {
		r := sg.S.Records[t.Name]
		if r == nil {
			continue
		}
		kept := adapterKeptField(sg, t)
		if kept == nil {
			continue
		}
		for _, ifaceName := range r.Impl {
			it := sg.ByName[ifaceName]
			if it == nil || !reader.IsInterface(it) || len(sg.IfaceMethods(it)) == 0 {
				continue
			}
			// the class must not already answer the kept object's interface
			if keptInfo := sg.TypeInfoOf(kept.Typ, kept.From); keptInfo != nil && reader.IsInterface(keptInfo) {
				if reader.Has(r.Impl, keptInfo.Name) {
					continue
				}
			}
			contract := sg.IfaceMethods(it)
			forwarded := 0
			total := 0
			firstFile, firstLine := "", 0
			for i := range sg.Methods[t] {
				md := &sg.Methods[t][i]
				if md.Decl.Body == nil || md.Recv == "" || !contract[md.Name] {
					continue
				}
				total++
				if adapterForwards(md, kept.Name) {
					forwarded++
					if firstFile == "" {
						firstFile, firstLine = md.From.Rel, sg.S.Line(md.Decl.Pos())
					}
				}
			}
			if total == 0 || 2*forwarded < total {
				continue
			}
			rows[it] = append(rows[it], row{StructType: t, Iface: it, File: firstFile, Line: firstLine})
		}
	}
	for it, list := range rows {
		sort.Slice(list, func(i, j int) bool { return list[i].StructType.Name < list[j].StructType.Name })
		parts := make([]string, 0, len(list))
		for _, one := range list {
			parts = append(parts, one.StructType.Name)
		}
		first := list[0]
		sg.add(first.StructType.Name, "adapter", it.Name, first.File, first.Line, parts)
	}
}

// adapterKeptField names the one foreign library object the class keeps, or nil.
func adapterKeptField(sg *sign, t *reader.TypeInfo) *reader.FieldInfo {
	var found *reader.FieldInfo
	for i := range sg.Fields[t] {
		f := &sg.Fields[t][i]
		if f.Embedded {
			continue
		}
		typ := reader.UnwrapParen(f.Typ)
		if star, ok := typ.(*ast.StarExpr); ok {
			typ = reader.UnwrapParen(star.X)
		}
		sel, ok := typ.(*ast.SelectorExpr)
		if !ok {
			continue // a local type, a plain type or a container: not a foreign object
		}
		id, ok := sel.X.(*ast.Ident)
		if !ok {
			continue
		}
		p, known := f.From.Imports[id.Name]
		if !known {
			continue
		}
		if _, local := sg.S.LocalDir(p); local {
			continue // an object of this project, not a foreign library
		}
		if reader.IsCarrierPath(p) {
			continue // a date, a stream, a logger, an identifier: carried, not adapted
		}
		if sg.KindOf(f.Typ, f.From, 0) != reader.KindObject {
			continue
		}
		if found != nil {
			return nil // two foreign objects: no one of them is the adapted one
		}
		found = f
	}
	return found
}

// adapterForwards answers whether a contract method passes a parameter to the kept object
// and returns its answer.
func adapterForwards(md *reader.MethodInfo, field string) bool {
	params := reader.ParamsOf(md.Decl)
	locals := map[string]bool{}
	for _, st := range reader.FlattenStmts(md.Decl.Body) {
		switch x := st.(type) {
		case *ast.AssignStmt:
			if len(x.Lhs) == 1 && len(x.Rhs) == 1 {
				if id, ok := reader.UnwrapParen(x.Lhs[0]).(*ast.Ident); ok {
					if call, ok := reader.UnwrapParen(x.Rhs[0]).(*ast.CallExpr); ok && isKeptCall(call, md.Recv, field) && callHasParam(call, params) {
						locals[id.Name] = true
					}
				}
			}
		case *ast.ReturnStmt:
			for _, res := range x.Results {
				if call, ok := reader.UnwrapParen(res).(*ast.CallExpr); ok && isKeptCall(call, md.Recv, field) {
					if callHasParam(call, params) {
						return true
					}
				}
				if id, ok := reader.UnwrapParen(res).(*ast.Ident); ok && locals[id.Name] {
					return true
				}
			}
		}
	}
	return false
}

func isKeptCall(call *ast.CallExpr, recv, field string) bool {
	sel, ok := reader.UnwrapParen(call.Fun).(*ast.SelectorExpr)
	if !ok {
		return false
	}
	base, ok := reader.UnwrapParen(sel.X).(*ast.SelectorExpr)
	if !ok {
		return false
	}
	id, ok := base.X.(*ast.Ident)
	return ok && id.Name == recv && base.Sel.Name == field
}

func callHasParam(call *ast.CallExpr, params map[string]bool) bool {
	found := false
	for _, arg := range call.Args {
		ast.Inspect(arg, func(n ast.Node) bool {
			if found {
				return false
			}
			if id, ok := n.(*ast.Ident); ok && params[id.Name] {
				found = true
				return false
			}
			return true
		})
		if found {
			break
		}
	}
	return found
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
