package chainofresponsibility

import (
	"sort"

	"lekalo14/analyzer/golang/reader"
)

type sign struct {
	*reader.Facts
	rows []reader.WrapRow
}

// New makes the sign of this pattern.
func New() reader.Sign { return &sign{} }

func (sg *sign) Read(f *reader.Facts) {
	sg.Facts = f
	for _, row := range f.WrapRows() {
		if row.Behavior == reader.WrapDecides {
			sg.rows = append(sg.rows, row)
		}
	}
}

func (sg *sign) Join(f *reader.Facts) {
	groups := map[*reader.TypeInfo][]reader.WrapRow{}
	for _, row := range sg.rows {
		groups[row.Iface] = append(groups[row.Iface], row)
	}
	for it, rows := range groups {
		sort.Slice(rows, func(i, j int) bool { return rows[i].StructType.Name < rows[j].StructType.Name })
		parts := make([]string, 0, len(rows))
		for _, row := range rows {
			parts = append(parts, row.StructType.Name)
		}
		first := rows[0]
		reader.AddGroup(first.StructType.Name, "chain_of_responsibility", it.Name, first.File, first.Line, parts)
	}
}
