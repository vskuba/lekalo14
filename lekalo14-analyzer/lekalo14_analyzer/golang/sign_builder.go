package main

import (
	"go/ast"
	"go/token"
	"sort"
)

func init() { goSigns = append(goSigns, findBuilder) }

// Builder: a type has three or more methods that set its own fields and hand itself, or a
// changed copy of itself, back; and a method that makes another object out of two or more of
// those fields and returns it. Fluent setters with no making method, and makers of text or of
// the builder itself, are not builders.

func findBuilder(sg *signFinder) {
	for _, t := range sg.structs {
		if sg.s.records[t.name] == nil {
			continue
		}
		setFields := map[string]bool{}
		setters := map[string]bool{}
		var makers []builderMake
		for i := range sg.methods[t] {
			md := &sg.methods[t][i]
			if md.decl.Body == nil || md.recv == "" {
				continue
			}
			if fields, ok := builderSetter(sg, md); ok {
				setters[md.name] = true
				for _, f := range fields {
					setFields[f] = true
				}
			}
			if make, ok := builderMaker(sg, md, t); ok {
				makers = append(makers, make)
			}
		}
		if len(setters) < 3 || len(makers) == 0 {
			continue
		}
		for _, make := range makers {
			if setters[make.method] {
				continue // the maker is a setter itself: it makes no other object
			}
			used := 0
			for _, f := range make.fields {
				if setFields[f] {
					used++
				}
			}
			if used < 2 {
				continue
			}
			addGroup(t.name, "builder", t.name, make.from.rel, make.line, []string{t.name, make.product})
			break
		}
	}
}

type builderMake struct {
	method  string
	from    *source
	line    int
	fields  []string
	product string
}

// builderSetter answers whether a method sets own fields and hands itself back.
func builderSetter(sg *signFinder, md *methodInfo) ([]string, bool) {
	if countFields(md.decl.Type.Params) == 0 {
		return nil, false
	}
	results := funcResults(md.decl)
	if len(results) != 1 || sg.typeInfoOf(results[0], md.from) != md.owner {
		return nil, false
	}
	// the body must write fields of the receiver (or of a local copy of it) and return it
	copies := map[string]bool{}
	fields := map[string]bool{}
	returnsSelf := false
	for _, st := range flattenStmts(md.decl.Body) {
		switch x := st.(type) {
		case *ast.AssignStmt:
			if len(x.Lhs) == 1 && len(x.Rhs) == 1 && x.Tok == token.DEFINE {
				if id, ok := unwrapParen(x.Lhs[0]).(*ast.Ident); ok {
					if rid, ok := unwrapParen(x.Rhs[0]).(*ast.Ident); ok && rid.Name == md.recv {
						copies[id.Name] = true // `c := b` keeps a copy of the receiver
					}
					if un, ok := unwrapParen(x.Rhs[0]).(*ast.UnaryExpr); ok && un.Op == token.MUL {
						if rid, ok := unwrapParen(un.X).(*ast.Ident); ok && rid.Name == md.recv {
							copies[id.Name] = true // `c := *b` keeps a copy of the receiver
						}
					}
				}
			}
			for _, lhs := range x.Lhs {
				if sel, ok := unwrapParen(lhs).(*ast.SelectorExpr); ok {
					if id, ok := unwrapParen(sel.X).(*ast.Ident); ok {
						if id.Name == md.recv || copies[id.Name] {
							fields[sel.Sel.Name] = true
						}
					}
				}
			}
		case *ast.ReturnStmt:
			for _, res := range x.Results {
				if id, ok := unwrapParen(res).(*ast.Ident); ok && (id.Name == md.recv || copies[id.Name]) {
					returnsSelf = true
				}
				if star, ok := unwrapParen(res).(*ast.StarExpr); ok {
					if id, ok := unwrapParen(star.X).(*ast.Ident); ok && (id.Name == md.recv || copies[id.Name]) {
						returnsSelf = true
					}
				}
			}
		}
	}
	if !returnsSelf || len(fields) == 0 {
		return nil, false
	}
	out := make([]string, 0, len(fields))
	for f := range fields {
		out = append(out, f)
	}
	sort.Strings(out)
	return out, true
}

// builderMaker answers whether a method returns an object made from receiver fields.
func builderMaker(sg *signFinder, md *methodInfo, t *typeInfo) (builderMake, bool) {
	results := funcResults(md.decl)
	if len(results) != 1 {
		return builderMake{}, false
	}
	product := sg.typeInfoOf(results[0], md.from)
	if product == nil || product == t {
		return builderMake{}, false
	}
	switch sg.kindOf(results[0], md.from, 0) {
	case kindObject, kindInterface:
	default:
		return builderMake{}, false
	}
	text := sg.exprText(results[0])
	if text == "iter.Seq" || text == "iter.Seq2" {
		return builderMake{}, false
	}
	// a local holding a product made from receiver fields, and the return of it
	built := map[string][]string{}
	for _, st := range flattenStmts(md.decl.Body) {
		switch x := st.(type) {
		case *ast.AssignStmt:
			if len(x.Lhs) == 1 && len(x.Rhs) == 1 {
				if id, ok := unwrapParen(x.Lhs[0]).(*ast.Ident); ok {
					if fields, ok := builderBuildFields(sg, md, x.Rhs[0], product); ok {
						built[id.Name] = fields
					}
				}
			}
		case *ast.ReturnStmt:
			for _, res := range x.Results {
				if id, ok := unwrapParen(res).(*ast.Ident); ok {
					if fields, ok := built[id.Name]; ok {
						return builderMake{method: md.name, from: md.from, line: md.line, fields: fields, product: product.name}, true
					}
					continue
				}
				if fields, ok := builderBuildFields(sg, md, res, product); ok {
					return builderMake{method: md.name, from: md.from, line: md.line, fields: fields, product: product.name}, true
				}
			}
		}
	}
	return builderMake{}, false
}

// builderBuildFields answers whether an expression makes the product from receiver fields,
// and names the fields it takes.
func builderBuildFields(sg *signFinder, md *methodInfo, e ast.Expr, product *typeInfo) ([]string, bool) {
	e = unwrapParen(e)
	if un, ok := e.(*ast.UnaryExpr); ok && un.Op == token.AND {
		e = unwrapParen(un.X)
	}
	switch x := e.(type) {
	case *ast.CompositeLit:
		if sg.typeInfoOf(x.Type, md.from) != product {
			return nil, false
		}
		var fields []string
		for _, el := range x.Elts {
			if kv, ok := el.(*ast.KeyValueExpr); ok {
				if sel, ok := unwrapParen(kv.Value).(*ast.SelectorExpr); ok {
					if id, ok := unwrapParen(sel.X).(*ast.Ident); ok && id.Name == md.recv {
						fields = append(fields, sel.Sel.Name)
					}
				}
			}
		}
		return fields, true
	case *ast.CallExpr:
		if sg.calleeResult(x, md) != product {
			return nil, false
		}
		var fields []string
		for _, arg := range x.Args {
			if sel, ok := unwrapParen(arg).(*ast.SelectorExpr); ok {
				if id, ok := unwrapParen(sel.X).(*ast.Ident); ok && id.Name == md.recv {
					fields = append(fields, sel.Sel.Name)
				}
			}
		}
		return fields, true
	}
	return nil, false
}

// calleeResult names the first answer type of a call, when it can be told.
func (sg *signFinder) calleeResult(call *ast.CallExpr, md *methodInfo) *typeInfo {
	switch f := unwrapParen(call.Fun).(type) {
	case *ast.Ident:
		if fn := sg.funcsByDir[md.from.dir+"\x00"+f.Name]; fn != nil {
			return sg.funcResult(fn)
		}
	case *ast.SelectorExpr:
		if id, ok := unwrapParen(f.X).(*ast.Ident); ok {
			if p, ok := md.from.imports[id.Name]; ok {
				if dir, local := sg.s.localDir(p); local {
					if fn := sg.funcsByDir[dir+"\x00"+f.Sel.Name]; fn != nil {
						return sg.funcResult(fn)
					}
				}
				return nil
			}
			if md2 := sg.methodByName(md.owner, f.Sel.Name); md2 != nil {
				return sg.methodResult(md2)
			}
		}
	}
	return nil
}
