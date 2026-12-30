package activerecord

import (
	"go/ast"
	"lekalo14/analyzer/golang/reader"
	"sort"
	"strings"
)

// Active Record: a struct is a row of a table (an ORM tag, gorm.Model inside, a TableName
// method, or an embedded project type that is itself a row) and a method writes the receiver
// itself to storage. A struct that only reads is no row of its own.

var arWrites = map[string]bool{"Save": true, "Create": true, "Updates": true, "Update": true,
	"Delete": true, "Insert": true, "FirstOrCreate": true, "FirstOrInit": true, "SaveChanges": true}

// The mapper name for a struct that is a row by its own mark, or "" when it is not.
func arOwnMark(sg *sign, t *reader.TypeInfo) string {
	st, ok := t.Spec.Type.(*ast.StructType)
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
	if reader.GormModel(sg.Facts, t) {
		return "gorm.Model"
	}
	if sg.MethodByName(t, "TableName") != nil {
		return "gorm.Model"
	}
	return ""
}

func arRow(sg *sign, t *reader.TypeInfo, seen map[*reader.TypeInfo]bool) string {
	if mark := arOwnMark(sg, t); mark != "" {
		return mark
	}
	if seen[t] {
		return ""
	}
	seen[t] = true
	st, ok := t.Spec.Type.(*ast.StructType)
	if !ok {
		return ""
	}
	for _, field := range st.Fields.List {
		if len(field.Names) != 0 {
			continue // a named field is a part, not a parent
		}
		inner := sg.S.TypeOf(reader.BaseName(field.Type), t.From)
		if inner != nil {
			if mark := arRow(sg, inner, seen); mark != "" {
				return mark
			}
		}
	}
	return ""
}

func arSelfWrite(sg *sign, t *reader.TypeInfo) bool {
	for _, md := range sg.Methods[t] {
		if md.Recv == "" || md.Decl.Body == nil {
			continue
		}
		found := false
		ast.Inspect(md.Decl.Body, func(n ast.Node) bool {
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
			arg := reader.UnwrapParen(call.Args[0])
			if unary, ok := arg.(*ast.UnaryExpr); ok && unary.Op.String() == "&" {
				arg = reader.UnwrapParen(unary.X)
			}
			if id, ok := arg.(*ast.Ident); ok && id.Name == md.Recv {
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

func (sg *sign) collect() {
	byMark := map[string][]*reader.TypeInfo{}
	lines := map[*reader.TypeInfo]int{}
	for _, t := range sg.Structs {
		mark := arRow(sg, t, map[*reader.TypeInfo]bool{})
		if mark == "" || !arSelfWrite(sg, t) {
			continue
		}
		byMark[mark] = append(byMark[mark], t)
		lines[t] = sg.S.Line(t.Spec.Pos())
	}
	for _, mark := range sortedKeys(byMark) {
		list := byMark[mark]
		if len(list) < 3 {
			continue
		}
		sort.Slice(list, func(i, j int) bool {
			if list[i].From.Rel != list[j].From.Rel {
				return list[i].From.Rel < list[j].From.Rel
			}
			return lines[list[i]] < lines[list[j]]
		})
		parts := make([]string, 0, len(list))
		for _, t := range list {
			parts = append(parts, t.Name)
		}
		first := list[0]
		sg.add(first.Name, "active_record", mark, first.From.Rel, lines[first], parts)
	}
}

func sortedKeys(m map[string][]*reader.TypeInfo) []string {
	keys := make([]string, 0, len(m))
	for k := range m {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	return keys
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

// Settle keeps an active record out of the domain model and repository groups.
func (*sign) Settle(f *reader.Facts) {
	rows := map[string]bool{}
	for _, groups := range reader.GroupsByRecord {
		for _, g := range groups {
			if g.Kind == "active_record" {
				for _, part := range g.Parts {
					rows[part] = true
				}
			}
		}
	}
	if len(rows) == 0 {
		return
	}
	for name, groups := range reader.GroupsByRecord {
		kept := groups[:0]
		for _, g := range groups {
			if g.Kind == "domain_model" || g.Kind == "repository" {
				parts := make([]string, 0, len(g.Parts))
				for _, part := range g.Parts {
					if !rows[part] {
						parts = append(parts, part)
					}
				}
				if len(parts) < 3 {
					continue
				}
				g.Parts = parts
			}
			kept = append(kept, g)
		}
		reader.GroupsByRecord[name] = kept
	}
}
