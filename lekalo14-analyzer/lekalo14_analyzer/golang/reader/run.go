// The reader: the facts of one Go project and the steps that prove the signs over them.
package reader

// Sign is one design pattern of the language: it reads its facts and joins them into groups.
type Sign interface {
	Read(*Facts)
	Join(*Facts)
}

// Settler is a sign that needs the groups other signs wrote; it runs after every Join.
type Settler interface {
	Settle(*Facts)
}

// Project is one scanned project: its records, the files read, the bad files and its facts.
type Project struct {
	Records []*Record
	Files   int
	Bad     []string
	Facts   *Facts
	Scanner *Scanner
}

// NewFacts makes the facts over a scanner that has already collected them.
func NewFacts(s *Scanner) *Facts {
	f := &Facts{
		S:          s,
		ByName:     map[string]*TypeInfo{},
		Fields:     map[*TypeInfo][]FieldInfo{},
		Methods:    map[*TypeInfo][]MethodInfo{},
		FuncsByDir: map[string]*FuncInfo{},
		Vars:       map[string]*VarInfo{},
	}
	f.Build()
	return f
}

// Read parses the project and collects its facts, with no sign yet.
func Read(root string, dirs []string) *Project {
	s := NewScanner(root)
	files, bad := s.Run(dirs)
	ResetGroups()
	return &Project{Records: s.RecordsList(), Files: files, Bad: bad, Facts: NewFacts(s), Scanner: s}
}

// Scan gives the records of a project without running the signs.
func Scan(root string, dirs []string) (out []*Record, files int, bad []string) {
	p := Read(root, dirs)
	return p.Records, p.Files, p.Bad
}

// Run runs every sign of the language and puts their groups on the records.
func (p *Project) Run(signs []Sign) {
	ResetGroups()
	for _, one := range signs {
		one.Read(p.Facts)
	}
	p.Facts.legacy()
	for _, one := range signs {
		one.Join(p.Facts)
	}
	for _, one := range signs {
		if settle, ok := one.(Settler); ok {
			settle.Settle(p.Facts)
		}
	}
	SortGroups()
}
