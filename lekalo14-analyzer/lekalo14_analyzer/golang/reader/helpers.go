package reader

import (
	"go/ast"
	"strings"
)

// FlattenStmts lists every statement of a body, in file order, including nested blocks.
func FlattenStmts(body *ast.BlockStmt) []ast.Stmt {
	var out []ast.Stmt
	var walk func(list []ast.Stmt)
	walk = func(list []ast.Stmt) {
		for _, st := range list {
			out = append(out, st)
			switch x := st.(type) {
			case *ast.BlockStmt:
				walk(x.List)
			case *ast.IfStmt:
				if x.Init != nil {
					walk([]ast.Stmt{x.Init})
				}
				walk(x.Body.List)
				if blk, ok := x.Else.(*ast.BlockStmt); ok {
					walk(blk.List)
				} else if x.Else != nil {
					walk([]ast.Stmt{x.Else})
				}
			case *ast.ForStmt:
				if x.Init != nil {
					walk([]ast.Stmt{x.Init})
				}
				walk(x.Body.List)
			case *ast.RangeStmt:
				walk(x.Body.List)
			case *ast.SwitchStmt:
				if x.Body != nil {
					for _, c := range x.Body.List {
						if cc, ok := c.(*ast.CaseClause); ok {
							walk(cc.Body)
						}
					}
				}
			case *ast.TypeSwitchStmt:
				if x.Body != nil {
					for _, c := range x.Body.List {
						if cc, ok := c.(*ast.CaseClause); ok {
							walk(cc.Body)
						}
					}
				}
			case *ast.SelectStmt:
				for _, cl := range x.Body.List {
					if cc, ok := cl.(*ast.CommClause); ok {
						walk(cc.Body)
					}
				}
			case *ast.LabeledStmt:
				walk([]ast.Stmt{x.Stmt})
			}
		}
	}
	walk(body.List)
	return out
}

// InterfaceOf names the contract of this project an expression of a type stands for.
func (sg *Facts) InterfaceOf(e ast.Expr, from *Source) *TypeInfo {
	one := sg.TypeInfoOf(e, from)
	if one == nil || !IsInterface(one) {
		return nil
	}
	if len(sg.IfaceMethods(one)) == 0 {
		return nil // the empty interface carries anything, it is no contract
	}
	return one
}

// ParamType gives the declared type of one parameter of a method.
func ParamType(md *MethodInfo, name string) ast.Expr {
	if md.Decl.Type.Params == nil {
		return nil
	}
	for _, p := range md.Decl.Type.Params.List {
		for _, n := range p.Names {
			if n.Name == name {
				return p.Type
			}
		}
	}
	return nil
}

// GormModel says the struct keeps gorm.Model inside and its file imports gorm.io/gorm.
func GormModel(sg *Facts, t *TypeInfo) bool {
	st, ok := t.Spec.Type.(*ast.StructType)
	if !ok {
		return false
	}
	for _, field := range st.Fields.List {
		typ := UnwrapParen(field.Type)
		if star, ok := typ.(*ast.StarExpr); ok {
			typ = UnwrapParen(star.X)
		}
		sel, ok := typ.(*ast.SelectorExpr)
		if !ok || sel.Sel.Name != "Model" {
			continue
		}
		id, ok := sel.X.(*ast.Ident)
		if !ok {
			continue
		}
		if t.From.Imports[id.Name] == "gorm.io/gorm" {
			return true
		}
	}
	return false
}

// HasImport says a source imports the given path.
func HasImport(from *Source, path string) bool {
	for _, one := range from.Imports {
		if one == path {
			return true
		}
	}
	return false
}

// HasImportPrefix says a source imports a path with the given prefix.
func HasImportPrefix(from *Source, prefix string) bool {
	for _, one := range from.Imports {
		if strings.HasPrefix(one, prefix) {
			return true
		}
	}
	return false
}
