package main

import (
	"go/ast"
	"go/token"
	"sort"
)

func init() { goSigns = append(goSigns, findNullObject) }

// Null object: a base struct declares methods that do nothing; one class embeds it and
// writes every one of them, each empty or returning a neutral value; a sibling embeds the
// same base and writes at least one of them with work. A parent that already does the work,
// or a stub that hands its argument back, is not a null object.

func findNullObject(sg *signFinder) {
	for _, base := range sg.structs {
		baseMethods := map[string]bool{}
		for _, md := range sg.methods[base] {
			if md.decl.Body == nil {
				continue
			}
			baseMethods[md.name] = true
		}
		if len(baseMethods) == 0 {
			continue
		}
		// the parent itself must do nothing: every method it writes is neutral
		parentIdle := true
		for i := range sg.methods[base] {
			md := &sg.methods[base][i]
			if md.decl.Body == nil || !neutralBody(md) {
				parentIdle = false
			}
		}
		if !parentIdle {
			continue
		}
		var nulls, siblings []*typeInfo
		var nullLines map[*typeInfo]struct {
			from *source
			line int
		}
		nullLines = map[*typeInfo]struct {
			from *source
			line int
		}{}
		for _, t := range sg.structs {
			if t == base || !embedsType(sg, t, base) {
				continue
			}
			own := map[string]*methodInfo{}
			for i := range sg.methods[t] {
				own[sg.methods[t][i].name] = &sg.methods[t][i]
			}
			covered := true
			for name := range baseMethods {
				md := own[name]
				if md == nil || md.decl.Body == nil || !neutralBody(md) {
					covered = false
					break
				}
			}
			if covered {
				nulls = append(nulls, t)
				if len(own) > 0 {
					for name := range baseMethods {
						if md := own[name]; md != nil {
							nullLines[t] = struct {
								from *source
								line int
							}{md.from, md.line}
							break
						}
					}
				}
				continue
			}
			// a sibling with work in at least one inherited method
			for name := range baseMethods {
				if md := own[name]; md != nil && md.decl.Body != nil && !neutralBody(md) {
					siblings = append(siblings, t)
					break
				}
			}
		}
		if len(nulls) == 0 || len(siblings) == 0 {
			continue
		}
		sort.Slice(nulls, func(i, j int) bool { return nulls[i].name < nulls[j].name })
		sort.Slice(siblings, func(i, j int) bool { return siblings[i].name < siblings[j].name })
		for _, n := range nulls {
			at := nullLines[n]
			parts := []string{n.name}
			for _, s := range siblings {
				parts = append(parts, s.name)
			}
			addGroup(n.name, "null_object", base.name, at.from.rel, at.line, parts)
		}
	}
}

func embedsType(sg *signFinder, t, base *typeInfo) bool {
	for _, f := range sg.fields[t] {
		if f.embedded && f.info == base {
			return true
		}
	}
	return false
}

// neutralBody says a method does nothing: an empty body, or one return of a neutral value.
func neutralBody(md *methodInfo) bool {
	if md.decl.Body == nil {
		return false
	}
	if len(md.decl.Body.List) == 0 {
		return true
	}
	if len(md.decl.Body.List) != 1 {
		return false
	}
	ret, ok := md.decl.Body.List[0].(*ast.ReturnStmt)
	if !ok || len(ret.Results) != 1 {
		return false
	}
	return neutralValue(ret.Results[0], md.recv)
}

func neutralValue(e ast.Expr, recv string) bool {
	switch x := unwrapParen(e).(type) {
	case *ast.Ident:
		switch x.Name {
		case "nil", "false":
			return true
		case recv:
			return true // hands itself back: nothing was done
		}
	case *ast.BasicLit:
		switch x.Kind {
		case token.INT:
			return x.Value == "0"
		case token.STRING:
			return x.Value == `""`
		}
	case *ast.CompositeLit:
		return len(x.Elts) == 0 // an empty list, an empty map, an empty object
	case *ast.UnaryExpr:
		if x.Op == token.SUB {
			return false // -1 is not a neutral zero
		}
	}
	return false
}
