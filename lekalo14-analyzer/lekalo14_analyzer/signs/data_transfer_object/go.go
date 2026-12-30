package datatransferobject

import (
	"go/ast"
	"go/token"
	"lekalo14/analyzer/golang/reader"
	"sort"
	"strings"
)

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

func dtoExprType(sg *sign, e ast.Expr, from *reader.Source) *reader.TypeInfo {
	e = reader.UnwrapParen(e)
	switch x := e.(type) {
	case *ast.CompositeLit:
		return sg.TypeInfoOf(x.Type, from)
	case *ast.UnaryExpr:
		if x.Op == token.AND {
			return dtoExprType(sg, x.X, from)
		}
	case *ast.CallExpr:
		if id, ok := x.Fun.(*ast.Ident); ok && id.Name == "new" && len(x.Args) == 1 {
			return sg.TypeInfoOf(x.Args[0], from)
		}
		if t := sg.TypeInfoOf(x.Fun, from); t != nil {
			return t
		}
	}
	return nil
}

func dtoImport(from *reader.Source, path string) bool {
	for _, one := range from.Imports {
		if one == path {
			return true
		}
	}
	return false
}

func dtoRequestType(e ast.Expr, from *reader.Source) bool {
	e = reader.UnwrapParen(e)
	if star, ok := e.(*ast.StarExpr); ok {
		return dtoRequestType(star.X, from)
	}
	sel, ok := e.(*ast.SelectorExpr)
	if !ok || sel.Sel.Name != "Request" {
		return false
	}
	id, ok := sel.X.(*ast.Ident)
	return ok && from.Imports[id.Name] == "net/http"
}

func dtoIsRequestBody(e ast.Expr, from *reader.Source, requests map[string]bool) bool {
	e = reader.UnwrapParen(e)
	sel, ok := e.(*ast.SelectorExpr)
	if !ok || sel.Sel.Name != "Body" {
		return false
	}
	id, ok := reader.UnwrapParen(sel.X).(*ast.Ident)
	return ok && requests[id.Name]
}

func dtoArgType(sg *sign, e ast.Expr, from *reader.Source, localTypes map[string]*reader.TypeInfo) *reader.TypeInfo {
	e = reader.UnwrapParen(e)
	if unary, ok := e.(*ast.UnaryExpr); ok && unary.Op == token.AND {
		e = reader.UnwrapParen(unary.X)
	}
	if id, ok := e.(*ast.Ident); ok {
		return localTypes[id.Name]
	}
	return dtoExprType(sg, e, from)
}

func dtoCarrier(sg *sign, t *reader.TypeInfo) bool {
	if t == nil || t.Spec == nil {
		return false
	}
	if _, ok := t.Spec.Type.(*ast.StructType); !ok {
		return false
	}
	if sg.ByName[t.Name] != t {
		return false
	}
	return len(sg.Methods[t]) == 0
}

func dtoBindMethod(from *reader.Source, method string) string {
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

func dtoContextFramework(e ast.Expr, from *reader.Source) string {
	e = reader.UnwrapParen(e)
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
	path := from.Imports[id.Name]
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

func dtoDecoderCall(call *ast.CallExpr, from *reader.Source, decoders map[string]bool, requests map[string]bool) bool {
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
	return ok && from.Imports[id.Name] == "encoding/json" && dtoIsRequestBody(inner.Args[0], from, requests)
}

func dtoDecodeArg(call *ast.CallExpr) ast.Expr {
	if len(call.Args) >= 1 {
		return call.Args[0]
	}
	return nil
}

func (sg *sign) collect() {
	found := map[string]map[*reader.TypeInfo]int{} // framework -> struct -> its line
	add := func(framework string, t *reader.TypeInfo) {
		if !dtoCarrier(sg, t) {
			return
		}
		if found[framework] == nil {
			found[framework] = map[*reader.TypeInfo]int{}
		}
		if _, seen := found[framework][t]; !seen {
			found[framework][t] = sg.S.Line(t.Spec.Pos())
		}
	}
	for _, from := range sg.S.Sources {
		knownFramework := false
		for _, path := range from.Imports {
			if strings.HasPrefix(path, "github.com/gin-gonic/gin") || strings.HasPrefix(path, "github.com/labstack/echo") ||
				strings.HasPrefix(path, "github.com/gofiber/fiber") || path == "encoding/json" {
				knownFramework = true
				break
			}
		}
		if !knownFramework {
			continue
		}
		for _, decl := range from.Tree.Decls {
			fn, ok := decl.(*ast.FuncDecl)
			if !ok || fn.Body == nil {
				continue
			}
			localTypes := map[string]*reader.TypeInfo{}
			contexts := map[string]string{}
			requests := map[string]bool{}
			decoders := map[string]bool{}
			addParams := func(fields *ast.FieldList) {
				if fields == nil {
					return
				}
				for _, field := range fields.List {
					t := sg.TypeInfoOf(field.Type, from)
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
							if t := sg.TypeInfoOf(x.Type, from); t != nil {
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
						if call, ok := reader.UnwrapParen(x.Values[i]).(*ast.CallExpr); ok {
							sel, ok := call.Fun.(*ast.SelectorExpr)
							if ok && sel.Sel.Name == "NewDecoder" && len(call.Args) > 0 {
								if id, ok := sel.X.(*ast.Ident); ok && from.Imports[id.Name] == "encoding/json" &&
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
						id, ok := reader.UnwrapParen(left).(*ast.Ident)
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
						if call, ok := reader.UnwrapParen(x.Rhs[i]).(*ast.CallExpr); ok {
							sel, ok := call.Fun.(*ast.SelectorExpr)
							if ok && sel.Sel.Name == "NewDecoder" && len(call.Args) > 0 {
								if pkg, ok := sel.X.(*ast.Ident); ok && from.Imports[pkg.Name] == "encoding/json" &&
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
						receiver, ok := reader.UnwrapParen(sel.X).(*ast.Ident)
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
			t    *reader.TypeInfo
			Line int
		}
		list := make([]row, 0, len(carriers))
		for t, line := range carriers {
			list = append(list, row{t: t, Line: line})
		}
		sort.Slice(list, func(i, j int) bool {
			if list[i].t.From.Rel != list[j].t.From.Rel {
				return list[i].t.From.Rel < list[j].t.From.Rel
			}
			if list[i].Line != list[j].Line {
				return list[i].Line < list[j].Line
			}
			return list[i].t.Name < list[j].t.Name
		})
		parts := make([]string, 0, len(list))
		for _, one := range list {
			parts = append(parts, one.t.Name)
		}
		first := list[0]
		sg.add(first.t.Name, "data_transfer_object", framework, first.t.From.Rel, first.Line, parts)
	}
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
