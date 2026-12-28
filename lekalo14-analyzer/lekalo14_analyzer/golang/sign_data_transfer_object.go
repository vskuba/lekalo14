package main

import (
	"go/ast"
	"go/token"
	"sort"
	"strings"
)

func init() { goSigns = append(goSigns, findDataTransferObject) }

// Data Transfer Object: three or more structs only carry data over a border and hold no work.
// The proof is a request bound by a framework or a serialiser, never the name of the struct.
// A struct with a method of its own is no carrier, and an import that resolves elsewhere is no proof.

var dtoBinders = map[string]map[string]bool{
	"gin": {
		"ShouldBind": true, "ShouldBindJSON": true, "ShouldBindQuery": true, "ShouldBindUri": true,
		"ShouldBindHeader": true, "ShouldBindWith": true, "ShouldBindBodyWith": true,
		"Bind": true, "BindJSON": true, "BindXML": true, "BindYAML": true, "MustBindWith": true,
		"ShouldBindXML": true, "ShouldBindYAML": true,
	},
	"echo": {
		"Bind": true, "BindJSON": true, "BindBody": true, "BindQuery": true,
		"BindPathParams": true, "BindHeaders": true,
	},
	"fiber": {
		"BodyParser": true, "QueryParser": true, "ParamsParser": true, "ReqHeaderParser": true,
	},
}

func dtoExprType(sg *signFinder, e ast.Expr, from *source) *typeInfo {
	e = unwrapParen(e)
	switch x := e.(type) {
	case *ast.CompositeLit:
		return sg.typeInfoOf(x.Type, from)
	case *ast.UnaryExpr:
		if x.Op == token.AND {
			return dtoExprType(sg, x.X, from)
		}
	case *ast.CallExpr:
		if id, ok := x.Fun.(*ast.Ident); ok && id.Name == "new" && len(x.Args) == 1 {
			return sg.typeInfoOf(x.Args[0], from)
		}
		if t := sg.typeInfoOf(x.Fun, from); t != nil {
			return t
		}
	}
	return nil
}

func dtoImport(from *source, path string) bool {
	for _, one := range from.imports {
		if one == path {
			return true
		}
	}
	return false
}

func dtoRequestType(e ast.Expr, from *source) bool {
	e = unwrapParen(e)
	if star, ok := e.(*ast.StarExpr); ok {
		return dtoRequestType(star.X, from)
	}
	sel, ok := e.(*ast.SelectorExpr)
	if !ok || sel.Sel.Name != "Request" {
		return false
	}
	id, ok := sel.X.(*ast.Ident)
	return ok && from.imports[id.Name] == "net/http"
}

func dtoIsRequestBody(e ast.Expr, from *source, requests map[string]bool) bool {
	e = unwrapParen(e)
	sel, ok := e.(*ast.SelectorExpr)
	if !ok || sel.Sel.Name != "Body" {
		return false
	}
	id, ok := unwrapParen(sel.X).(*ast.Ident)
	return ok && requests[id.Name]
}

func dtoArgType(sg *signFinder, e ast.Expr, from *source, localTypes map[string]*typeInfo) *typeInfo {
	e = unwrapParen(e)
	if unary, ok := e.(*ast.UnaryExpr); ok && unary.Op == token.AND {
		e = unwrapParen(unary.X)
	}
	if id, ok := e.(*ast.Ident); ok {
		return localTypes[id.Name]
	}
	return dtoExprType(sg, e, from)
}

func dtoCarrier(sg *signFinder, t *typeInfo) bool {
	if t == nil || t.spec == nil {
		return false
	}
	if _, ok := t.spec.Type.(*ast.StructType); !ok {
		return false
	}
	if sg.byName[t.name] != t {
		return false
	}
	return len(sg.methods[t]) == 0
}

func dtoBindMethod(from *source, method string) string {
	for _, framework := range []string{"gin", "echo", "fiber"} {
		if !dtoBinders[framework][method] {
			continue
		}
		switch framework {
		case "gin":
			if dtoImport(from, "github.com/gin-gonic/gin") {
				return framework
			}
		case "echo":
			if dtoImport(from, "github.com/labstack/echo") || dtoImport(from, "github.com/labstack/echo/v4") ||
				dtoImport(from, "github.com/labstack/echo/v3") || dtoImport(from, "github.com/labstack/echo/v5") {
				return framework
			}
		case "fiber":
			if dtoImport(from, "github.com/gofiber/fiber") || dtoImport(from, "github.com/gofiber/fiber/v2") ||
				dtoImport(from, "github.com/gofiber/fiber/v3") {
				return framework
			}
		}
	}
	return ""
}

func dtoContextFramework(e ast.Expr, from *source) string {
	e = unwrapParen(e)
	if star, ok := e.(*ast.StarExpr); ok {
		return dtoContextFramework(star.X, from)
	}
	sel, ok := e.(*ast.SelectorExpr)
	if !ok {
		return ""
	}
	id, ok := sel.X.(*ast.Ident)
	if !ok {
		return ""
	}
	path := from.imports[id.Name]
	switch {
	case path == "github.com/gin-gonic/gin" && sel.Sel.Name == "Context":
		return "gin"
	case (path == "github.com/labstack/echo" || strings.HasPrefix(path, "github.com/labstack/echo/v")) && sel.Sel.Name == "Context":
		return "echo"
	case (path == "github.com/gofiber/fiber" || strings.HasPrefix(path, "github.com/gofiber/fiber/v")) && sel.Sel.Name == "Ctx":
		return "fiber"
	}
	return ""
}

func dtoDecoderCall(call *ast.CallExpr, from *source, decoders map[string]bool, requests map[string]bool) bool {
	sel, ok := call.Fun.(*ast.SelectorExpr)
	if !ok || sel.Sel.Name != "Decode" || len(call.Args) == 0 {
		return false
	}
	if id, ok := sel.X.(*ast.Ident); ok {
		return decoders[id.Name] && dtoImport(from, "encoding/json")
	}
	inner, ok := sel.X.(*ast.CallExpr)
	if !ok {
		return false
	}
	fun, ok := inner.Fun.(*ast.SelectorExpr)
	if !ok || fun.Sel.Name != "NewDecoder" || len(inner.Args) == 0 {
		return false
	}
	id, ok := fun.X.(*ast.Ident)
	return ok && from.imports[id.Name] == "encoding/json" && dtoIsRequestBody(inner.Args[0], from, requests)
}

func dtoDecodeArg(call *ast.CallExpr) ast.Expr {
	if len(call.Args) >= 1 {
		return call.Args[0]
	}
	return nil
}

func findDataTransferObject(sg *signFinder) {
	found := map[string]map[*typeInfo]int{} // framework -> struct -> its line
	add := func(framework string, t *typeInfo) {
		if !dtoCarrier(sg, t) {
			return
		}
		if found[framework] == nil {
			found[framework] = map[*typeInfo]int{}
		}
		if _, seen := found[framework][t]; !seen {
			found[framework][t] = sg.s.line(t.spec.Pos())
		}
	}
	for _, from := range sg.s.sources {
		knownFramework := false
		for _, path := range from.imports {
			if strings.HasPrefix(path, "github.com/gin-gonic/gin") || strings.HasPrefix(path, "github.com/labstack/echo") ||
				strings.HasPrefix(path, "github.com/gofiber/fiber") || path == "encoding/json" {
				knownFramework = true
				break
			}
		}
		if !knownFramework {
			continue
		}
		for _, decl := range from.tree.Decls {
			fn, ok := decl.(*ast.FuncDecl)
			if !ok || fn.Body == nil {
				continue
			}
			localTypes := map[string]*typeInfo{}
			contexts := map[string]string{}
			requests := map[string]bool{}
			decoders := map[string]bool{}
			addParams := func(fields *ast.FieldList) {
				if fields == nil {
					return
				}
				for _, field := range fields.List {
					t := sg.typeInfoOf(field.Type, from)
					ctx := dtoContextFramework(field.Type, from)
					isRequest := dtoRequestType(field.Type, from)
					if t == nil && ctx == "" && !isRequest {
						continue
					}
					for _, name := range field.Names {
						if name == nil || name.Name == "_" {
							continue
						}
						if t != nil {
							localTypes[name.Name] = t
						}
						if ctx != "" {
							contexts[name.Name] = ctx
						}
						if isRequest {
							requests[name.Name] = true
						}
					}
				}
			}
			addParams(fn.Recv)
			addParams(fn.Type.Params)
			ast.Inspect(fn.Body, func(n ast.Node) bool {
				switch x := n.(type) {
				case *ast.ValueSpec:
					for i, name := range x.Names {
						if name == nil || name.Name == "_" {
							continue
						}
						delete(localTypes, name.Name)
						delete(contexts, name.Name)
						delete(requests, name.Name)
						delete(decoders, name.Name)
						if x.Type != nil {
							if t := sg.typeInfoOf(x.Type, from); t != nil {
								localTypes[name.Name] = t
							}
							if ctx := dtoContextFramework(x.Type, from); ctx != "" {
								contexts[name.Name] = ctx
							}
							if dtoRequestType(x.Type, from) {
								requests[name.Name] = true
							}
						}
						if i >= len(x.Values) {
							continue
						}
						if t := dtoExprType(sg, x.Values[i], from); t != nil {
							localTypes[name.Name] = t
						}
						if call, ok := unwrapParen(x.Values[i]).(*ast.CallExpr); ok {
							sel, ok := call.Fun.(*ast.SelectorExpr)
							if ok && sel.Sel.Name == "NewDecoder" && len(call.Args) > 0 {
								if id, ok := sel.X.(*ast.Ident); ok && from.imports[id.Name] == "encoding/json" &&
									dtoIsRequestBody(call.Args[0], from, requests) {
									decoders[name.Name] = true
								}
							}
						}
					}
				case *ast.AssignStmt:
					if len(x.Lhs) != len(x.Rhs) {
						return true
					}
					for i, left := range x.Lhs {
						id, ok := unwrapParen(left).(*ast.Ident)
						if !ok || id.Name == "_" {
							continue
						}
						delete(localTypes, id.Name)
						delete(contexts, id.Name)
						delete(requests, id.Name)
						delete(decoders, id.Name)
						if t := dtoExprType(sg, x.Rhs[i], from); t != nil {
							localTypes[id.Name] = t
						}
						if call, ok := unwrapParen(x.Rhs[i]).(*ast.CallExpr); ok {
							sel, ok := call.Fun.(*ast.SelectorExpr)
							if ok && sel.Sel.Name == "NewDecoder" && len(call.Args) > 0 {
								if pkg, ok := sel.X.(*ast.Ident); ok && from.imports[pkg.Name] == "encoding/json" &&
									dtoIsRequestBody(call.Args[0], from, requests) {
									decoders[id.Name] = true
								}
							}
						}
					}
				case *ast.CallExpr:
					sel, ok := x.Fun.(*ast.SelectorExpr)
					if !ok {
						return true
					}
					if dtoDecoderCall(x, from, decoders, requests) {
						if len(x.Args) > 0 {
							add("encoding/json", dtoArgType(sg, x.Args[0], from, localTypes))
						}
						return true
					}
					framework := dtoBindMethod(from, sel.Sel.Name)
					if framework != "" {
						receiver, ok := unwrapParen(sel.X).(*ast.Ident)
						if !ok || contexts[receiver.Name] != framework {
							return true
						}
						if arg := dtoDecodeArg(x); arg != nil {
							add(framework, dtoArgType(sg, arg, from, localTypes))
						}
					}
				}
				return true
			})
		}
	}
	for framework, carriers := range found {
		if len(carriers) < 3 {
			continue
		}
		type row struct {
			t    *typeInfo
			line int
		}
		list := make([]row, 0, len(carriers))
		for t, line := range carriers {
			list = append(list, row{t: t, line: line})
		}
		sort.Slice(list, func(i, j int) bool {
			if list[i].t.from.rel != list[j].t.from.rel {
				return list[i].t.from.rel < list[j].t.from.rel
			}
			if list[i].line != list[j].line {
				return list[i].line < list[j].line
			}
			return list[i].t.name < list[j].t.name
		})
		parts := make([]string, 0, len(list))
		for _, one := range list {
			parts = append(parts, one.t.name)
		}
		first := list[0]
		addGroup(first.t.name, "data_transfer_object", framework, first.t.from.rel, first.line, parts)
	}
}
