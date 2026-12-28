package main

import (
	"go/ast"
	"sort"
	"strings"
)

func init() { goSigns = append(goSigns, findActiveRecord) }

// Active Record: a struct is a row of a table (an ORM tag, gorm.Model inside, a TableName
// method, or an embedded project type that is itself a row) and a method writes the receiver
// itself to storage. A struct that only reads is no row of its own.

var arWrites = map[string]bool{"Save": true, "Create": true, "Updates": true, "Update": true,
	"Delete": true, "Insert": true, "FirstOrCreate": true, "FirstOrInit": true, "SaveChanges": true}

// The mapper name for a struct that is a row by its own mark, or "" when it is not.
func arOwnMark(sg *signFinder, t *typeInfo) string {
	st, ok := t.spec.Type.(*ast.StructType)
	if !ok {
		return ""
	}
	for _, field := range st.Fields.List {
		if field.Tag != nil {
			if strings.Contains(field.Tag.Value, `gorm:"`) {
				return "gorm.Model"
			}
			if strings.Contains(field.Tag.Value, `xorm:"`) {
				return "xorm"
			}
		}
	}
	if gormModel(sg, t) {
		return "gorm.Model"
	}
	if sg.methodByName(t, "TableName") != nil {
		return "gorm.Model"
	}
	return ""
}

func arRow(sg *signFinder, t *typeInfo, seen map[*typeInfo]bool) string {
	if mark := arOwnMark(sg, t); mark != "" {
		return mark
	}
	if seen[t] {
		return ""
	}
	seen[t] = true
	st, ok := t.spec.Type.(*ast.StructType)
	if !ok {
		return ""
	}
	for _, field := range st.Fields.List {
		if len(field.Names) != 0 {
			continue // a named field is a part, not a parent
		}
		inner := sg.s.typeOf(baseName(field.Type), t.from)
		if inner != nil {
			if mark := arRow(sg, inner, seen); mark != "" {
				return mark
			}
		}
	}
	return ""
}

func arSelfWrite(sg *signFinder, t *typeInfo) bool {
	for _, md := range sg.methods[t] {
		if md.recv == "" || md.decl.Body == nil {
			continue
		}
		found := false
		ast.Inspect(md.decl.Body, func(n ast.Node) bool {
			if found {
				return false
			}
			call, ok := n.(*ast.CallExpr)
			if !ok || len(call.Args) == 0 {
				return true
			}
			sel, ok := call.Fun.(*ast.SelectorExpr)
			if !ok || !arWrites[sel.Sel.Name] {
				return true
			}
			arg := unwrapParen(call.Args[0])
			if unary, ok := arg.(*ast.UnaryExpr); ok && unary.Op.String() == "&" {
				arg = unwrapParen(unary.X)
			}
			if id, ok := arg.(*ast.Ident); ok && id.Name == md.recv {
				found = true
			}
			return true
		})
		if found {
			return true
		}
	}
	return false
}

func findActiveRecord(sg *signFinder) {
	byMark := map[string][]*typeInfo{}
	lines := map[*typeInfo]int{}
	for _, t := range sg.structs {
		mark := arRow(sg, t, map[*typeInfo]bool{})
		if mark == "" || !arSelfWrite(sg, t) {
			continue
		}
		byMark[mark] = append(byMark[mark], t)
		lines[t] = sg.s.line(t.spec.Pos())
	}
	for _, mark := range sortedKeys(byMark) {
		list := byMark[mark]
		if len(list) < 3 {
			continue
		}
		sort.Slice(list, func(i, j int) bool {
			if list[i].from.rel != list[j].from.rel {
				return list[i].from.rel < list[j].from.rel
			}
			return lines[list[i]] < lines[list[j]]
		})
		parts := make([]string, 0, len(list))
		for _, t := range list {
			parts = append(parts, t.name)
		}
		first := list[0]
		addGroup(first.name, "active_record", mark, first.from.rel, lines[first], parts)
	}
}

func sortedKeys(m map[string][]*typeInfo) []string {
	keys := make([]string, 0, len(m))
	for k := range m {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	return keys
}
