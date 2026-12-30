package pagecontroller

import (
	"go/ast"
	"go/token"
	"lekalo14/analyzer/golang/reader"
	"sort"
	"strings"
)

// Page Controller: three or more functions or methods answer the requests of a web framework.
// The framework is known by its resolved import path, and its router by a constructor or a
// parameter type from that path; a route call is then its verb with the handler as a value.
// A local package with the same names in its path is not the framework and proves nothing.

type pageRoute struct {
	framework string
	From      *reader.Source
	Line      int
	handler   string
}

func pageFramework(path string) string {
	switch {
	case path == "net/http":
		return "net/http"
	case path == "github.com/gin-gonic/gin":
		return "gin"
	case path == "github.com/labstack/echo" || strings.HasPrefix(path, "github.com/labstack/echo/v"):
		return "echo"
	case path == "github.com/go-chi/chi" || strings.HasPrefix(path, "github.com/go-chi/chi/v"):
		return "chi"
	case path == "github.com/gofiber/fiber" || strings.HasPrefix(path, "github.com/gofiber/fiber/v"):
		return "fiber"
	case path == "github.com/gorilla/mux":
		return "gorilla/mux"
	}
	return ""
}

func pageConstructor(sg *sign, call *ast.CallExpr, from *reader.Source) string {
	sel, ok := call.Fun.(*ast.SelectorExpr)
	if !ok {
		return ""
	}
	id, ok := sel.X.(*ast.Ident)
	if !ok {
		return ""
	}
	fw := pageFramework(from.Imports[id.Name])
	if fw == "" {
		return ""
	}
	switch fw {
	case "gin":
		if sel.Sel.Name == "New" || sel.Sel.Name == "Default" {
			return fw
		}
	case "echo":
		if sel.Sel.Name == "New" {
			return fw
		}
	case "chi":
		if sel.Sel.Name == "NewRouter" {
			return fw
		}
	case "fiber":
		if sel.Sel.Name == "New" {
			return fw
		}
	case "gorilla/mux":
		if sel.Sel.Name == "NewRouter" {
			return fw
		}
	case "net/http":
		if sel.Sel.Name == "NewServeMux" {
			return fw
		}
	}
	return ""
}

func pageTypeFramework(e ast.Expr, from *reader.Source) string {
	e = reader.UnwrapParen(e)
	if star, ok := e.(*ast.StarExpr); ok {
		return pageTypeFramework(star.X, from)
	}
	sel, ok := e.(*ast.SelectorExpr)
	if !ok {
		return ""
	}
	id, ok := sel.X.(*ast.Ident)
	if !ok {
		return ""
	}
	fw := pageFramework(from.Imports[id.Name])
	if fw == "" {
		return ""
	}
	name := sel.Sel.Name
	switch fw {
	case "gin":
		if name == "Engine" || name == "IRoutes" || name == "IRouter" || name == "RouterGroup" {
			return fw
		}
	case "echo":
		if name == "Echo" || name == "Group" || name == "Router" {
			return fw
		}
	case "chi":
		if name == "Mux" || name == "Router" {
			return fw
		}
	case "fiber":
		if name == "App" || name == "Router" {
			return fw
		}
	case "gorilla/mux":
		if name == "Router" || name == "Route" {
			return fw
		}
	case "net/http":
		if name == "ServeMux" {
			return fw
		}
	}
	return ""
}

func pageRouteCall(fw, method string) bool {
	switch fw {
	case "gin":
		switch method {
		case "GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS", "Any", "Handle", "Match":
			return true
		}
	case "echo":
		switch method {
		case "GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS", "TRACE", "CONNECT", "Any", "Add", "Match":
			return true
		}
	case "chi":
		switch method {
		case "Get", "Post", "Put", "Delete", "Patch", "Head", "Options", "Trace", "Connect", "Handle", "HandleFunc", "Method", "MethodFunc":
			return true
		}
	case "fiber":
		switch method {
		case "Get", "Post", "Put", "Delete", "Patch", "Head", "Options", "Trace", "Connect", "All", "Add":
			return true
		}
	case "gorilla/mux":
		switch method {
		case "HandleFunc", "Handle", "HandlerFunc", "Handler":
			return true
		}
	case "net/http":
		switch method {
		case "HandleFunc", "Handle":
			return true
		}
	}
	return false
}

func pageHandlerArg(fw, method string, args []ast.Expr) ast.Expr {
	if len(args) == 0 {
		return nil
	}
	if fw == "echo" {
		switch method {
		case "Add", "Match":
			if len(args) >= 3 {
				return args[2]
			}
			return nil
		default:
			if len(args) >= 2 {
				return args[1]
			}
			return nil
		}
	}
	return args[len(args)-1]
}

func pageExprFramework(sg *sign, e ast.Expr, known map[string]string, from *reader.Source) string {
	e = reader.UnwrapParen(e)
	switch x := e.(type) {
	case *ast.Ident:
		return known[x.Name]
	case *ast.CallExpr:
		if fw := pageConstructor(sg, x, from); fw != "" {
			return fw
		}
		sel, ok := x.Fun.(*ast.SelectorExpr)
		if !ok {
			return ""
		}
		switch sel.Sel.Name {
		case "Group", "Use", "With", "Route", "Subrouter", "Path", "PathPrefix", "Methods", "Name", "Host", "Queries", "Headers", "Scheme":
			return pageExprFramework(sg, sel.X, known, from)
		}
	}
	return ""
}

func pageExprType(sg *sign, e ast.Expr, from *reader.Source) *reader.TypeInfo {
	e = reader.UnwrapParen(e)
	switch x := e.(type) {
	case *ast.CompositeLit:
		return sg.TypeInfoOf(x.Type, from)
	case *ast.UnaryExpr:
		if x.Op == token.AND {
			return pageExprType(sg, x.X, from)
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

func pageVarType(sg *sign, vi *reader.VarInfo) *reader.TypeInfo {
	if vi == nil {
		return nil
	}
	if vi.Typ != nil {
		return sg.TypeInfoOf(vi.Typ, vi.From)
	}
	return pageExprType(sg, vi.Value, vi.From)
}

func pageMethodName(sg *sign, t *reader.TypeInfo, name string) string {
	if t == nil {
		return ""
	}
	if md := sg.MethodByName(t, name); md != nil {
		return sg.MethodFullName(md)
	}
	return ""
}

func pageHandler(sg *sign, e ast.Expr, from *reader.Source, localTypes map[string]*reader.TypeInfo) string {
	e = reader.UnwrapParen(e)
	if call, ok := e.(*ast.CallExpr); ok {
		if sel, ok := call.Fun.(*ast.SelectorExpr); ok && sel.Sel.Name == "HandlerFunc" && len(call.Args) == 1 {
			if id, ok := sel.X.(*ast.Ident); ok && from.Imports[id.Name] == "net/http" {
				return pageHandler(sg, call.Args[0], from, localTypes)
			}
		}
	}
	switch x := e.(type) {
	case *ast.Ident:
		if fi := sg.FuncsByDir[from.Dir+"\x00"+x.Name]; fi != nil {
			return fi.Name
		}
	case *ast.SelectorExpr:
		if id, ok := x.X.(*ast.Ident); ok {
			if p, ok := from.Imports[id.Name]; ok {
				if dir, local := sg.S.LocalDir(p); local {
					if fi := sg.FuncsByDir[dir+"\x00"+x.Sel.Name]; fi != nil {
						return fi.Name
					}
				} else if localTypes[id.Name] == nil {
					// a handler of a library (net/http/pprof) is no logic of this project
					return ""
				}
			}
			if t := localTypes[id.Name]; t != nil {
				if found := pageMethodName(sg, t, x.Sel.Name); found != "" {
					return found
				}
			}
			if vi := sg.LookupVar(from, id.Name); vi != nil {
				if found := pageMethodName(sg, pageVarType(sg, vi), x.Sel.Name); found != "" {
					return found
				}
			}
			return sg.ExprText(x)
		}
	}
	return ""
}

func pageRoutes(sg *sign, node ast.Node, from *reader.Source, known map[string]string, localTypes map[string]*reader.TypeInfo, out map[string][]pageRoute) {
	ast.Inspect(node, func(n ast.Node) bool {
		switch x := n.(type) {
		case *ast.ValueSpec:
			for i, name := range x.Names {
				if name == nil || name.Name == "_" {
					continue
				}
				delete(known, name.Name)
				delete(localTypes, name.Name)
				if x.Type != nil {
					if fw := pageTypeFramework(x.Type, from); fw != "" {
						known[name.Name] = fw
					}
					if t := sg.TypeInfoOf(x.Type, from); t != nil {
						localTypes[name.Name] = t
					}
				}
				if i < len(x.Values) {
					if fw := pageExprFramework(sg, x.Values[i], known, from); fw != "" {
						known[name.Name] = fw
					}
					if t := pageExprType(sg, x.Values[i], from); t != nil {
						localTypes[name.Name] = t
					}
				}
			}
		case *ast.AssignStmt:
			if len(x.Lhs) == len(x.Rhs) {
				for i, left := range x.Lhs {
					id, ok := reader.UnwrapParen(left).(*ast.Ident)
					if !ok || id.Name == "_" {
						continue
					}
					delete(known, id.Name)
					delete(localTypes, id.Name)
					if fw := pageExprFramework(sg, x.Rhs[i], known, from); fw != "" {
						known[id.Name] = fw
					}
					if t := pageExprType(sg, x.Rhs[i], from); t != nil {
						localTypes[id.Name] = t
					}
				}
			}
		case *ast.CallExpr:
			sel, ok := x.Fun.(*ast.SelectorExpr)
			if !ok {
				return true
			}
			args := x.Args
			handler := pageHandlerArg("", sel.Sel.Name, args)
			var fw string
			if id, ok := sel.X.(*ast.Ident); ok {
				if pageFramework(from.Imports[id.Name]) == "net/http" {
					if fw = pageFramework(from.Imports[id.Name]); pageRouteCall(fw, sel.Sel.Name) {
						handler = pageHandlerArg(fw, sel.Sel.Name, args)
					} else {
						return true
					}
				}
			}
			if fw == "" {
				fw = pageExprFramework(sg, sel.X, known, from)
				if fw == "" || !pageRouteCall(fw, sel.Sel.Name) {
					return true
				}
				handler = pageHandlerArg(fw, sel.Sel.Name, args)
			}
			if handler == nil {
				return true
			}
			part := pageHandler(sg, handler, from, localTypes)
			if part != "" {
				out[fw] = append(out[fw], pageRoute{framework: fw, From: from, Line: sg.S.Line(x.Pos()), handler: part})
			}
		}
		return true
	})
}

func pageParams(sg *sign, fields *ast.FieldList, from *reader.Source, known map[string]string, localTypes map[string]*reader.TypeInfo) {
	if fields == nil {
		return
	}
	for _, field := range fields.List {
		for _, name := range field.Names {
			if name == nil || name.Name == "_" {
				continue
			}
			if fw := pageTypeFramework(field.Type, from); fw != "" {
				known[name.Name] = fw
			}
			if t := sg.TypeInfoOf(field.Type, from); t != nil {
				localTypes[name.Name] = t
			}
		}
	}
}

// gqlgen: the root operations are the exported methods taking a context.Context first, on the
// concrete types handed out by the Query, Mutation and Subscription accessors of *Resolver.
// Only those types count: a field resolver embeds *Resolver too, and proves nothing by that alone.
var gqlgenAccessors = map[string]bool{"Query": true, "Mutation": true, "Subscription": true}

func gqlgenTypeName(e ast.Expr) string {
	switch t := reader.UnwrapParen(e).(type) {
	case *ast.StarExpr:
		return gqlgenTypeName(t.X)
	case *ast.UnaryExpr:
		if t.Op == token.AND {
			return gqlgenTypeName(t.X)
		}
	case *ast.CompositeLit:
		return reader.BaseName(t.Type)
	case *ast.CallExpr:
		if id, ok := t.Fun.(*ast.Ident); ok && id.Name == "new" && len(t.Args) == 1 {
			return gqlgenTypeName(t.Args[0])
		}
	}
	return reader.BaseName(e)
}

func gqlgenRootTypes(sg *sign, from *reader.Source) map[string]bool {
	roots := map[string]bool{}
	for _, decl := range from.Tree.Decls {
		fn, ok := decl.(*ast.FuncDecl)
		if !ok || fn.Body == nil || fn.Recv == nil || len(fn.Recv.List) == 0 || !gqlgenAccessors[fn.Name.Name] ||
			reader.BaseName(fn.Recv.List[0].Type) != "Resolver" {
			continue
		}
		ast.Inspect(fn.Body, func(n ast.Node) bool {
			if rs, ok := n.(*ast.ReturnStmt); ok {
				for _, e := range rs.Results {
					if name := gqlgenTypeName(e); name != "" && name != "nil" {
						roots[name] = true
					}
				}
			}
			return true
		})
		if len(roots) == 0 && fn.Type.Results != nil && len(fn.Type.Results.List) > 0 {
			if name := gqlgenTypeName(fn.Type.Results.List[0].Type); name != "" && sg.S.TypeOf(name, from) != nil {
				roots[name] = true
			}
		}
	}
	return roots
}

func gqlgenContextFirst(md reader.MethodInfo) bool {
	if md.Decl.Type == nil || md.Decl.Type.Params == nil || len(md.Decl.Type.Params.List) == 0 {
		return false
	}
	sel, ok := reader.UnwrapParen(md.Decl.Type.Params.List[0].Type).(*ast.SelectorExpr)
	if !ok {
		return false
	}
	id, ok := sel.X.(*ast.Ident)
	return ok && sel.Sel.Name == "Context" && md.From.Imports[id.Name] == "context"
}

func pageGQLGen(sg *sign, routes map[string][]pageRoute) {
	for _, from := range sg.S.Sources {
		known := false
		for _, path := range from.Imports {
			if strings.HasPrefix(path, "github.com/99designs/gqlgen") {
				known = true
				break
			}
		}
		if !known {
			continue
		}
		for name := range gqlgenRootTypes(sg, from) {
			t := sg.S.TypeOf(name, from)
			if t == nil {
				continue
			}
			for i := range sg.Methods[t] {
				md := sg.Methods[t][i]
				if !ast.IsExported(md.Name) || !gqlgenContextFirst(md) {
					continue
				}
				routes["gqlgen"] = append(routes["gqlgen"], pageRoute{framework: "gqlgen", From: md.From, Line: md.Line, handler: sg.MethodFullName(&md)})
			}
		}
	}
}

func (sg *sign) collect() {
	routes := map[string][]pageRoute{}
	pageGQLGen(sg, routes)
	varsBySource := map[*reader.Source][]*reader.VarInfo{}
	for _, vi := range sg.VarList {
		varsBySource[vi.From] = append(varsBySource[vi.From], vi)
	}
	for _, from := range sg.S.Sources {
		knownFramework := false
		for _, path := range from.Imports {
			if pageFramework(path) != "" {
				knownFramework = true
				break
			}
		}
		if !knownFramework {
			continue
		}
		globals := map[string]string{}
		globalTypes := map[string]*reader.TypeInfo{}
		for _, vi := range varsBySource[from] {
			globals[vi.Name] = pageExprFramework(sg, vi.Value, globals, from)
			if t := pageVarType(sg, vi); t != nil {
				globalTypes[vi.Name] = t
			}
		}
		for _, decl := range from.Tree.Decls {
			fn, ok := decl.(*ast.FuncDecl)
			if !ok || fn.Body == nil {
				continue
			}
			known := map[string]string{}
			for name, fw := range globals {
				known[name] = fw
			}
			localTypes := map[string]*reader.TypeInfo{}
			for name, t := range globalTypes {
				localTypes[name] = t
			}
			pageParams(sg, fn.Recv, from, known, localTypes)
			pageParams(sg, fn.Type.Params, from, known, localTypes)
			pageRoutes(sg, fn.Body, from, known, localTypes, routes)
		}
	}
	for fw, rows := range routes {
		if len(rows) == 0 {
			continue
		}
		parts := make([]string, 0, len(rows))
		for _, one := range rows {
			parts = append(parts, one.handler)
		}
		if len(reader.UniqueSorted(parts)) < 3 {
			continue
		}
		sort.Slice(rows, func(i, j int) bool {
			if rows[i].From.Rel != rows[j].From.Rel {
				return rows[i].From.Rel < rows[j].From.Rel
			}
			if rows[i].Line != rows[j].Line {
				return rows[i].Line < rows[j].Line
			}
			return rows[i].handler < rows[j].handler
		})
		first := rows[0]
		sg.add(first.From.Module, "page_controller", fw, first.From.Rel, first.Line, parts)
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
