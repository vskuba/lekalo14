package pipesandfilters

import (
	"go/ast"

	"lekalo14/analyzer/golang/reader"
)

type row struct {
	record string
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

	for _, b := range sg.Bodies {
		if b.Decl.Body == nil {
			continue
		}
		env := sg.EnvOf(b)
		kept := map[string][]string{}
		var through func(ast.Expr, string) []string
		through = func(e ast.Expr, name string) []string {
			call, ok := reader.UnwrapParen(e).(*ast.CallExpr)
			if !ok {
				return nil
			}
			var inner []string
			hasName := false
			for _, arg := range call.Args {
				if id, ok := reader.UnwrapParen(arg).(*ast.Ident); ok && id.Name == name {
					hasName = true
				}
				if c, ok := reader.UnwrapParen(arg).(*ast.CallExpr); ok && len(inner) == 0 {
					if ch := through(c, name); len(ch) > 0 {
						inner = ch
					}
				}
			}
			callee := sg.CalleeName(call, b.From, env)
			if callee == "" {
				return nil
			}
			if !hasName && len(inner) == 0 {
				return nil
			}
			return append(inner, callee)
		}
		var read func([]ast.Stmt)
		read = func(stmts []ast.Stmt) {
			for _, step := range stmts {
				switch x := step.(type) {
				case *ast.IfStmt:
					if x.Else == nil && !sg.EndsFlow(x.Body.List) {
						read(x.Body.List)
					}
				case *ast.AssignStmt:
					if len(x.Lhs) == len(x.Rhs) {
						for i, lhs := range x.Lhs {
							if id, ok := lhs.(*ast.Ident); ok {
								kept[id.Name] = append(kept[id.Name], through(x.Rhs[i], id.Name)...)
							}
						}
					} else if len(x.Rhs) == 1 {
						for _, lhs := range x.Lhs {
							if id, ok := lhs.(*ast.Ident); ok {
								kept[id.Name] = append(kept[id.Name], through(x.Rhs[0], id.Name)...)
							}
						}
					}
				}
			}
		}
		read(b.Decl.Body.List)
		for _, steps := range kept {
			if len(reader.UniqueSorted(steps)) < 2 {
				continue
			}
			all := reader.UniqueSorted(steps)
			var parts []string
			for _, one := range all {
				if one != b.FullName {
					parts = append(parts, one)
				}
			}
			if len(parts) < 3 {
				continue
			}
			sg.rows = append(sg.rows, row{record: sg.BodyRecordName(b), name: b.FullName, file: b.From.Rel, line: b.Line, parts: parts})
		}
	}

	stages := map[string]bool{}
	stageBodies := map[string]*reader.BodyRef{}
	for _, b := range sg.Bodies {
		if sg.IsStage(b) {
			stages[b.FullName] = true
			stageBodies[b.FullName] = b
		}
	}
	if len(stages) < 3 {
		return
	}
	memo := map[string][]string{}
	visiting := map[string]bool{}
	var stageChain func(string) []string
	stageChain = func(name string) []string {
		if c, ok := memo[name]; ok {
			return c
		}
		if visiting[name] {
			return []string{name}
		}
		visiting[name] = true
		b := stageBodies[name]
		body := sg.ChannelChain(b, stages, true)
		chain := append([]string{name}, body...)
		if len(body) > 0 {
			last := body[len(body)-1]
			if _, ok := stageBodies[last]; ok && !visiting[last] {
				down := stageChain(last)
				if len(down) > 1 {
					chain = append(chain, down[1:]...)
				}
			}
		}
		visiting[name] = false
		chain = dedupe(chain)
		memo[name] = chain
		return chain
	}
	for name, b := range stageBodies {
		chain := dedupe(stageChain(name))
		if len(chain) < 3 {
			continue
		}
		sg.rows = append(sg.rows, row{record: sg.BodyRecordName(b), name: name, file: b.From.Rel, line: b.Line, parts: chain})
	}
	for _, b := range sg.Bodies {
		if _, ok := stageBodies[b.FullName]; ok {
			continue
		}
		chain := dedupe(sg.ChannelChain(b, stages, false))
		if len(chain) < 3 {
			continue
		}
		sg.rows = append(sg.rows, row{record: sg.BodyRecordName(b), name: b.FullName, file: b.From.Rel, line: b.Line, parts: chain})
	}

}

func (sg *sign) Join(f *reader.Facts) {
	for _, one := range sg.rows {
		reader.AddGroup(one.record, "pipes_and_filters", one.name, one.file, one.line, one.parts)
	}
}

func (sg *sign) CalleeName(call *ast.CallExpr, from *reader.Source, env map[string]*reader.TypeInfo) string {
	switch f := reader.UnwrapParen(call.Fun).(type) {
	case *ast.Ident:
		if fn := sg.FuncsByDir[from.Dir+"\x00"+f.Name]; fn != nil {
			return fn.Name
		}
	case *ast.SelectorExpr:
		if id, ok := f.X.(*ast.Ident); ok {
			if _, local := env[id.Name]; local {
				if base := env[id.Name]; base != nil {
					if md := sg.MethodByName(base, f.Sel.Name); md != nil {
						return sg.MethodFullName(md)
					}
				}
			} else if p, ok := from.Imports[id.Name]; ok {
				if dir, local := sg.S.LocalDir(p); local {
					if fn := sg.FuncsByDir[dir+"\x00"+f.Sel.Name]; fn != nil {
						return fn.Name
					}
				}
				return ""
			}
		}
		if base := sg.InferType(f.X, env, from); base != nil {
			if md := sg.MethodByName(base, f.Sel.Name); md != nil {
				return sg.MethodFullName(md)
			}
		}
	}
	return ""
}

func (sg *sign) EndsFlow(list []ast.Stmt) bool {
	if len(list) == 0 {
		return false
	}
	last := list[len(list)-1]
	switch last.(type) {
	case *ast.ReturnStmt, *ast.BranchStmt:
		return true
	}
	return sg.IsRaise(last)
}

func (sg *sign) IsStage(b *reader.BodyRef) bool {
	if b.Decl.Body == nil {
		return false
	}
	if reader.CountFields(b.Decl.Type.Params) != 1 || reader.CountFields(b.Decl.Type.Results) != 1 {
		return false
	}
	p, ok := reader.UnwrapParen(b.Decl.Type.Params.List[0].Type).(*ast.ChanType)
	if !ok {
		return false
	}
	r, ok := reader.UnwrapParen(b.Decl.Type.Results.List[0].Type).(*ast.ChanType)
	if !ok {
		return false
	}
	return sg.S.TypeText(p.Value, b.From) == sg.S.TypeText(r.Value, b.From)
}

func cloneChains(in map[string][]string) map[string][]string {
	out := make(map[string][]string, len(in))
	for k, v := range in {
		out[k] = append([]string{}, v...)
	}
	return out
}

func contains(one []string, name string) bool {
	for _, s := range one {
		if s == name {
			return true
		}
	}
	return false
}

func (sg *sign) ChannelChain(b *reader.BodyRef, stages map[string]bool, strict bool) []string {
	typeEnv := sg.EnvOf(b)
	chEnv := map[string][]string{}
	if b.Decl.Type.Params != nil {
		for _, p := range b.Decl.Type.Params.List {
			if _, ok := reader.UnwrapParen(p.Type).(*ast.ChanType); !ok {
				continue
			}
			for _, n := range p.Names {
				chEnv[n.Name] = nil
			}
		}
	}
	best := []string{}
	consider := func(chain []string) {
		if len(reader.UniqueSorted(chain)) > len(reader.UniqueSorted(best)) {
			best = append([]string{}, chain...)
		}
	}
	var chainFrom func(ast.Expr, map[string][]string) ([]string, bool)
	chainFrom = func(e ast.Expr, env map[string][]string) ([]string, bool) {
		e = reader.UnwrapParen(e)
		switch x := e.(type) {
		case *ast.Ident:
			if c, ok := env[x.Name]; ok {
				return append([]string{}, c...), true
			}
		case *ast.CallExpr:
			callee := sg.CalleeName(x, b.From, typeEnv)
			if callee == "" || !stages[callee] {
				return nil, false
			}
			var argChain []string
			found := false
			for _, arg := range x.Args {
				if c, ok := chainFrom(arg, env); ok {
					argChain = c
					found = true
					break
				}
			}
			if strict && !found {
				return nil, false
			}
			if contains(argChain, callee) {
				return argChain, true
			}
			return append(argChain, callee), true
		}
		return nil, false
	}
	var walk func([]ast.Stmt, map[string][]string)
	walk = func(stmts []ast.Stmt, env map[string][]string) {
		for _, st := range stmts {
			switch x := st.(type) {
			case *ast.AssignStmt:
				if len(x.Lhs) == len(x.Rhs) {
					for i, lhs := range x.Lhs {
						id, ok := lhs.(*ast.Ident)
						if !ok {
							continue
						}
						if c, ok := chainFrom(x.Rhs[i], env); ok {
							env[id.Name] = c
							consider(c)
						} else if rid, ok := reader.UnwrapParen(x.Rhs[i]).(*ast.Ident); ok {
							if c, ok := env[rid.Name]; ok {
								env[id.Name] = append([]string{}, c...)
								consider(c)
							} else {
								delete(env, id.Name)
							}
						} else {
							delete(env, id.Name)
						}
					}
				} else if len(x.Rhs) == 1 && len(x.Lhs) > 0 {
					if id, ok := x.Lhs[0].(*ast.Ident); ok {
						if c, ok := chainFrom(x.Rhs[0], env); ok {
							env[id.Name] = c
							consider(c)
						} else {
							delete(env, id.Name)
						}
					}
				}
			case *ast.DeclStmt:
				gd, ok := x.Decl.(*ast.GenDecl)
				if !ok {
					continue
				}
				for _, spec := range gd.Specs {
					vs, ok := spec.(*ast.ValueSpec)
					if !ok {
						continue
					}
					for i, n := range vs.Names {
						if len(vs.Values) == len(vs.Names) {
							if c, ok := chainFrom(vs.Values[i], env); ok {
								env[n.Name] = c
								consider(c)
							} else {
								delete(env, n.Name)
							}
						} else if len(vs.Values) == 1 && len(vs.Names) > 1 && i == 0 {
							if c, ok := chainFrom(vs.Values[0], env); ok {
								env[n.Name] = c
								consider(c)
							} else {
								delete(env, n.Name)
							}
						} else if vs.Type != nil {
							if _, ok := reader.UnwrapParen(vs.Type).(*ast.ChanType); ok {
								env[n.Name] = nil
							}
						}
					}
				}
			case *ast.ExprStmt:
				if call, ok := x.X.(*ast.CallExpr); ok {
					if c, ok := chainFrom(call, env); ok {
						consider(c)
					}
				}
			case *ast.ReturnStmt:
				for _, res := range x.Results {
					if c, ok := chainFrom(res, env); ok {
						consider(c)
					}
				}
			case *ast.IfStmt:
				if x.Init != nil {
					walk([]ast.Stmt{x.Init}, env)
				}
				walk(x.Body.List, cloneChains(env))
				if x.Else != nil {
					switch e := x.Else.(type) {
					case *ast.BlockStmt:
						walk(e.List, cloneChains(env))
					case *ast.IfStmt:
						walk([]ast.Stmt{e}, cloneChains(env))
					}
				}
			case *ast.ForStmt:
				if x.Init != nil {
					walk([]ast.Stmt{x.Init}, env)
				}
				walk(x.Body.List, cloneChains(env))
			case *ast.RangeStmt:
				walk(x.Body.List, cloneChains(env))
			case *ast.BlockStmt:
				walk(x.List, cloneChains(env))
			case *ast.SwitchStmt:
				if x.Body != nil {
					for _, c := range x.Body.List {
						if cc, ok := c.(*ast.CaseClause); ok {
							walk(cc.Body, cloneChains(env))
						}
					}
				}
			case *ast.TypeSwitchStmt:
				if x.Body != nil {
					for _, c := range x.Body.List {
						if cc, ok := c.(*ast.CaseClause); ok {
							walk(cc.Body, cloneChains(env))
						}
					}
				}
			case *ast.SelectStmt:
				if x.Body != nil {
					for _, c := range x.Body.List {
						if cc, ok := c.(*ast.CommClause); ok {
							walk(cc.Body, cloneChains(env))
						}
					}
				}
			case *ast.GoStmt:
				if c, ok := chainFrom(x.Call, env); ok {
					consider(c)
				}
			case *ast.DeferStmt:
				if c, ok := chainFrom(x.Call, env); ok {
					consider(c)
				}
			case *ast.LabeledStmt:
				walk([]ast.Stmt{x.Stmt}, env)
			}
		}
	}
	walk(b.Decl.Body.List, chEnv)
	return best
}

func dedupe(one []string) []string {
	seen := map[string]bool{}
	out := make([]string, 0, len(one))
	for _, name := range one {
		if name == "" || seen[name] {
			continue
		}
		seen[name] = true
		out = append(out, name)
	}
	return out
}
