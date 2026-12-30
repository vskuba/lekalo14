package observer

import (
	"go/ast"
	"go/token"
	"lekalo14/analyzer/golang/reader"
	"sort"
)

// Observer: a type keeps a list, or a map of lists, of objects or functions that others hand to it;
// one method puts its own parameter into it, another method walks the list and calls every kept one,
// or hands it on, as a statement whose answer nobody takes. A list that is read for the data of its
// objects, emptied in the walk's own method, replaced or gathered from, is a keeper, a queue or a
// pipeline, not a subject.

type observerLoop struct {
	From    *reader.Source
	callPos token.Pos       // where the first kept one is called
	start   token.Pos       // where the loop begins
	end     token.Pos       // where the loop ends
	enclose string          // the name of the method the loop stands in
	called  string          // the name of the method called on every kept one, empty for a plain call
	handed  map[string]bool // names handed to the kept ones inside the loop
	madeUse bool            // an object made in the method is handed over and used after
}

type observerClass struct {
	Owner    *reader.TypeInfo
	lists    map[string]ast.Expr   // field -> the type of one kept thing
	maps     map[string]bool       // fields that are maps of lists
	puts     map[string][]ast.Expr // field -> types of the parameters put in
	reads    map[string]bool       // fields some method reads for the data of the kept ones
	loops    map[string][]observerLoop
	siblings map[string][]string // a field of the same objects invalidates its lists
}

func (sg *sign) collect() {
	findObserverMapTypes(sg)
	findObserverSingleFunc(sg)
	// read: one class at a time: which fields keep, which methods put, call or read.
	var classes []*observerClass
	for _, t := range sg.Structs {
		if sg.S.Records[t.Name] == nil {
			continue
		}
		if oc := readObserver(sg, t); oc != nil {
			classes = append(classes, oc)
		}
	}
	// join: a parameter put and a bare call of all kept ones prove the same field, and nobody reads it.
	for _, oc := range classes {
		fields := make([]string, 0, len(oc.lists))
		for name := range oc.lists {
			fields = append(fields, name)
		}
		sort.Strings(fields)
		for _, name := range fields {
			if oc.reads[name] || len(oc.puts[name]) == 0 || len(oc.loops[name]) == 0 {
				continue
			}
			loops := append([]observerLoop{}, oc.loops[name]...)
			sort.Slice(loops, func(i, j int) bool {
				if loops[i].From.Rel != loops[j].From.Rel {
					return loops[i].From.Rel < loops[j].From.Rel
				}
				return loops[i].callPos < loops[j].callPos
			})
			for _, loop := range loops {
				if loop.called != "" && loop.called == loop.enclose {
					continue // a composite calls the same method on its parts
				}
				if loop.madeUse {
					continue // an object built here and handed on is a build, not a notice
				}
				parts := []string{oc.Owner.Name}
				for _, cand := range append(append([]ast.Expr{}, oc.puts[name]...), oc.lists[name]) {
					if iface := sg.InterfaceOf(cand, oc.Owner.From); iface != nil {
						parts = append(parts, sg.BelowTypes(iface)...)
						break
					}
				}
				sg.add(oc.Owner.Name, "observer", oc.Owner.Name, loop.From.Rel, sg.S.Line(loop.callPos), parts)
				break
			}
		}
	}
}

func readObserver(sg *sign, t *reader.TypeInfo) *observerClass {
	lists := map[string]ast.Expr{}
	maps := map[string]bool{}
	for _, f := range sg.Fields[t] {
		if f.Embedded {
			continue
		}
		elt := keptElt(f.Typ)
		if elt == nil {
			continue
		}
		switch sg.KindOf(elt, f.From, 0) {
		case reader.KindObject, reader.KindInterface, reader.KindFunc:
			lists[f.Name] = elt
			_, isMap := reader.UnwrapParen(f.Typ).(*ast.MapType)
			maps[f.Name] = isMap
		}
	}
	if len(lists) == 0 {
		return nil
	}
	oc := &observerClass{Owner: t, lists: lists, maps: maps, puts: map[string][]ast.Expr{},
		reads: map[string]bool{}, loops: map[string][]observerLoop{}, siblings: map[string][]string{}}
	for name, elt := range lists {
		key := heldKey(sg, elt, t.From)
		for _, f := range sg.Fields[t] {
			if f.Embedded || f.Name == name {
				continue
			}
			if heldKey(sg, f.Typ, t.From) == key {
				oc.siblings[f.Name] = append(oc.siblings[f.Name], name)
			}
		}
	}
	for i := range sg.Methods[t] {
		md := &sg.Methods[t][i]
		if md.Decl.Body == nil || md.Recv == "" {
			continue
		}
		readObserverMethod(sg, oc, md)
	}
	return oc
}

// keptElt gives the type of one kept thing of a list field: `[]T` or a map of lists `map[K][]T`.
func keptElt(e ast.Expr) ast.Expr {
	e = reader.UnwrapParen(e)
	if elt, ok := sliceOf(e); ok {
		return elt
	}
	if _, val, ok := reader.MapOf(e); ok {
		if elt, ok := sliceOf(val); ok {
			return elt
		}
	}
	return nil
}

// stripIndexes walks out of `s.f[key]` to the field itself.
func stripIndexes(e ast.Expr) ast.Expr {
	e = reader.UnwrapParen(e)
	for {
		switch t := e.(type) {
		case *ast.IndexExpr:
			e = reader.UnwrapParen(t.X)
		case *ast.IndexListExpr:
			e = reader.UnwrapParen(t.X)
		default:
			return e
		}
	}
}

// isNilExpr says an expression is the word nil.
func isAppend(c *ast.CallExpr) bool {
	id, ok := c.Fun.(*ast.Ident)
	return ok && id.Name == "append"
}

func isNilExpr(e ast.Expr) bool {
	id, ok := reader.UnwrapParen(e).(*ast.Ident)
	return ok && id.Name == "nil"
}

// readObserverMethod writes down what one method does with the kept lists of its class.
func readObserverMethod(sg *sign, oc *observerClass, md *reader.MethodInfo) {
	recv, params := md.Recv, reader.ParamsOf(md.Decl)
	copies := map[string]string{} // a local holding a kept list: name -> field
	listBase := func(e ast.Expr) (string, bool) {
		switch y := stripIndexes(e).(type) {
		case *ast.SelectorExpr:
			id, ok := y.X.(*ast.Ident)
			if !ok || id.Name != recv {
				return "", false
			}
			if _, one := oc.lists[y.Sel.Name]; one {
				return y.Sel.Name, true
			}
		case *ast.Ident:
			if f, one := copies[y.Name]; one {
				return f, true
			}
		}
		return "", false
	}
	whole := func(e ast.Expr) bool { // the list itself, not one entry of it
		switch reader.UnwrapParen(e).(type) {
		case *ast.IndexExpr, *ast.IndexListExpr:
			return false
		}
		return true
	}
	fieldRef := func(e ast.Expr) (string, bool) {
		if e == nil {
			return "", false
		}
		return listBase(e)
	}
	// the facts of one method: puts, plain writes, notify and identity walks, reads.
	puts, writesPlain, scans, reads := map[string][]ast.Expr{}, map[string]bool{}, map[string]bool{}, map[string]bool{}
	loops := map[string][]observerLoop{}
	markRead := func(f string) {
		if _, one := oc.lists[f]; one {
			reads[f] = true
		}
	}
	siblingOf := func(e ast.Expr) {
		base, ok := stripIndexes(e).(*ast.SelectorExpr)
		if !ok {
			return
		}
		if id, is := base.X.(*ast.Ident); is && id.Name == recv {
			for _, cand := range oc.siblings[base.Sel.Name] {
				reads[cand] = true // the same objects live in another field, and are read there
			}
		}
	}
	// skip keeps the nodes of a proven walk out of the second read of the same body.
	skip := map[ast.Node]bool{}
	// mark writes down a read of the kept objects: the list taken apart, its entries called or valued.
	var mark func(e ast.Expr, argPos bool)
	markAll := func(n ast.Node) {
		if n == nil || skip[n] {
			return
		}
		if e, ok := n.(ast.Expr); ok {
			mark(e, false)
			return
		}
		ast.Inspect(n, func(x ast.Node) bool {
			if x == nil {
				return false
			}
			if skip[x] {
				return false
			}
			if _, is := x.(*ast.FuncLit); is && x != n {
				return false
			}
			if y, ok := x.(ast.Expr); ok {
				mark(y, false)
			}
			return true
		})
	}
	mark = func(e ast.Expr, argPos bool) {
		if e == nil {
			return
		}
		switch x := reader.UnwrapParen(e).(type) {
		case *ast.CallExpr:
			if id, ok := x.Fun.(*ast.Ident); ok && (id.Name == "len" || id.Name == "cap") && len(x.Args) == 1 {
				return // the size of the list is not the data of its objects
			}
			if isAppend(x) && len(x.Args) > 0 {
				mark(x.Args[0], true) // append takes the list, not its objects
				for _, arg := range x.Args[1:] {
					mark(arg, true)
				}
				return
			}
			mark(x.Fun, false) // a call on a kept field, or of a kept function
			for _, arg := range x.Args {
				mark(arg, true)
			}
		case *ast.SelectorExpr:
			if f, ok := fieldRef(x); ok {
				if !argPos {
					markRead(f) // the list itself is taken as a value or called upon
				}
				return
			}
			siblingOf(x)
			mark(x.X, false) // a field of the kept one is read for its data
		case *ast.Ident:
			if f, ok := fieldRef(x); ok {
				if !argPos {
					markRead(f)
				}
				return
			}
			siblingOf(x)
		case *ast.IndexExpr:
			if f, ok := fieldRef(x); ok {
				if !oc.maps[f] || !argPos {
					markRead(f) // an entry is taken out: the objects are read, not notified
				}
				return
			}
			siblingOf(x)
			mark(x.X, false)
			mark(x.Index, true)
		case *ast.IndexListExpr:
			if f, ok := fieldRef(x); ok {
				if !oc.maps[f] || !argPos {
					markRead(f)
				}
				return
			}
			siblingOf(x)
			mark(x.X, false)
		case *ast.SliceExpr:
			if f, ok := fieldRef(x); ok {
				markRead(f) // a part of the list is taken: a queue being emptied
				return
			}
			siblingOf(x)
			mark(x.X, false)
		case *ast.BinaryExpr:
			if one, is := reader.IsNilCheck(x); is {
				mark(one, true) // `s.f == nil` asks the list itself, not its objects
				return
			}
			mark(x.X, argPos)
			mark(x.Y, argPos)
		case *ast.UnaryExpr:
			mark(x.X, argPos)
		case *ast.Ellipsis:
			mark(x.Elt, false) // `f(s.list...)` spreads the objects out
		case *ast.CompositeLit:
			for _, el := range x.Elts {
				mark(el, true)
			}
		case *ast.KeyValueExpr:
			mark(x.Key, true)
			mark(x.Value, true)
		case *ast.FuncLit:
			// a closure that keeps the callback is not a call of it
		}
	}

	var stmts func(list []ast.Stmt)
	stmts = func(list []ast.Stmt) {
		for _, st := range list {
			if skip[st] {
				continue
			}
			switch x := st.(type) {
			case *ast.RangeStmt:
				field, ok := fieldRef(x.X)
				if !ok {
					markAll(x.X)
					if x.Body != nil {
						stmts(x.Body.List)
					}
					continue
				}
				if !whole(x.X) && !oc.maps[field] {
					markRead(field) // one entry walked is not the whole list: a queue or a getter
					if x.Body != nil {
						stmts(x.Body.List)
					}
					continue
				}
				loop, kind := rangeLoopOf(md, x, fieldRef)
				switch kind {
				case loopNotify:
					loops[field] = append(loops[field], loop)
					skip[x.X] = true
					stmts(x.Body.List)
					delete(skip, x.X)
				case loopScan:
					scans[field] = true
					stmts(x.Body.List)
				default:
					markRead(field)
					if x.Body != nil {
						stmts(x.Body.List)
					}
				}
			case *ast.ForStmt:
				field, loop, take, kind := indexLoopOf(md, x, fieldRef, oc)
				if kind == loopNone {
					if x.Init != nil {
						stmts([]ast.Stmt{x.Init})
					}
					if x.Cond != nil {
						markAll(x.Cond)
					}
					if x.Body != nil {
						stmts(x.Body.List)
					}
					if x.Post != nil {
						markAll(x.Post)
					}
					continue
				}
				if kind == loopNotify {
					loops[field] = append(loops[field], loop)
				} else {
					scans[field] = true
				}
				if take != nil {
					skip[take] = true
				}
				skip[x] = true // the walk header of a queue reads nothing by itself
				if x.Body != nil {
					stmts(x.Body.List)
				}
				delete(skip, x)
				if take != nil {
					delete(skip, take)
				}
			case *ast.AssignStmt:
				wrote := false
				for _, lhs := range x.Lhs {
					field, ok := fieldRef(lhs)
					if !ok {
						continue
					}
					wrote = true
					if len(x.Rhs) != 1 {
						writesPlain[field] = true
						continue
					}
					call, isCall := reader.UnwrapParen(x.Rhs[0]).(*ast.CallExpr)
					if !isCall || !isAppend(call) || len(call.Args) < 2 {
						writesPlain[field] = true // an emptied or replaced list
						continue
					}
					if base, is := fieldRef(call.Args[0]); !is || base != field ||
						(!whole(call.Args[0]) && !oc.maps[field]) {
						writesPlain[field] = true
						continue
					}
					if whole(lhs) && !sg.IsPointerRecv(md) {
						continue // a write to a copy of the receiver keeps nothing, and reads nothing
					}
					for _, arg := range call.Args[1:] {
						name := ""
						if ell, is := arg.(*ast.Ellipsis); is {
							arg = reader.UnwrapParen(ell.Elt)
						}
						if id, is := arg.(*ast.Ident); is && params[id.Name] {
							name = id.Name
						}
						if name == "" {
							markAll(arg) // a kept thing that is not a parameter: the list fills itself
							continue
						}
						if typ := reader.ParamType(md, name); typ != nil {
							puts[field] = append(puts[field], typ)
						}
					}
				}
				if wrote {
					continue
				}
				if len(x.Lhs) == 1 && len(x.Rhs) == 1 && x.Tok == token.DEFINE {
					if id, is := x.Lhs[0].(*ast.Ident); is && id.Name != "_" {
						if f, is := listBase(x.Rhs[0]); is && (whole(x.Rhs[0]) || oc.maps[f]) {
							copies[id.Name] = f // `lst := s.f` keeps the same list in a local name
							continue
						}
					}
				}
				for _, rhs := range x.Rhs {
					markAll(rhs)
				}
			case *ast.ExprStmt:
				call, ok := x.X.(*ast.CallExpr)
				if !ok {
					markAll(x.X)
					continue
				}
				mark(call, false)
			case *ast.DeferStmt:
				mark(x.Call, false)
			case *ast.GoStmt:
				mark(x.Call, false)
			case *ast.IfStmt:
				if x.Init != nil {
					stmts([]ast.Stmt{x.Init})
				}
				markAll(x.Cond)
				stmts(x.Body.List)
				if blk, is := x.Else.(*ast.BlockStmt); is {
					stmts(blk.List)
				} else if x.Else != nil {
					stmts([]ast.Stmt{x.Else})
				}
			case *ast.ReturnStmt:
				for _, res := range x.Results {
					markAll(res)
				}
			case *ast.BlockStmt:
				stmts(x.List)
			case *ast.SwitchStmt:
				if x.Tag != nil {
					markAll(x.Tag)
				}
				stmts(x.Body.List)
			case *ast.TypeSwitchStmt:
				if x.Assign != nil {
					markAll(x.Assign)
				}
				stmts(x.Body.List)
			case *ast.SelectStmt:
				for _, cl := range x.Body.List {
					stmts([]ast.Stmt{cl})
				}
			case *ast.CommClause:
				if x.Comm != nil {
					stmts([]ast.Stmt{x.Comm})
				}
				stmts(x.Body)
			case *ast.CaseClause:
				for _, one := range x.List {
					markAll(one)
				}
				stmts(x.Body)
			case *ast.SendStmt:
				markAll(x.Chan)
				markAll(x.Value)
			case *ast.IncDecStmt:
				markAll(x.X)
			case *ast.BranchStmt, *ast.LabeledStmt:
				markAll(st)
			case *ast.DeclStmt:
				gd, is := x.Decl.(*ast.GenDecl)
				if !is {
					continue
				}
				for _, spec := range gd.Specs {
					vs, is := spec.(*ast.ValueSpec)
					if !is {
						continue
					}
					if len(vs.Values) == 1 && len(vs.Names) == 1 {
						id := vs.Names[0]
						if f, ok := listBase(vs.Values[0]); ok && id != nil && (whole(vs.Values[0]) || oc.maps[f]) {
							copies[id.Name] = f
							continue
						}
					}
					for _, one := range vs.Values {
						markAll(one)
					}
				}
			}
		}
	}
	stmts(md.Decl.Body.List)

	// merge the facts of this method: a plain write where a notice walks drains the list;
	// an identity walk only serves a remove method, and that one writes the field.
	made := builtMade(md)
	for field, list := range loops {
		if writesPlain[field] {
			reads[field] = true // the same method empties or replaces what it walks: a queue, not a subject
			continue
		}
		for i := range list {
			for name, at := range made {
				if at >= list[i].start || !list[i].handed[name] {
					continue
				}
				if usedAfter(md.Decl.Body, name, list[i].end) {
					list[i].madeUse = true
					break
				}
			}
		}
		oc.loops[field] = append(oc.loops[field], list...)
	}
	for field := range scans {
		if !writesPlain[field] && len(loops[field]) == 0 {
			reads[field] = true // a walk that only seeks an object and takes nothing out is a getter
		}
	}
	for field, list := range puts {
		oc.puts[field] = append(oc.puts[field], list...)
	}
	for field := range reads {
		oc.reads[field] = true
	}
}

// builtMade names the locals a method fills with a newly made thing, and where the write stands.
func builtMade(md *reader.MethodInfo) map[string]token.Pos {
	made := map[string]token.Pos{}
	var walk func(list []ast.Stmt)
	walk = func(list []ast.Stmt) {
		for _, st := range list {
			switch y := st.(type) {
			case *ast.AssignStmt:
				if len(y.Rhs) == 1 && builtThing(y.Rhs[0]) {
					for _, lhs := range y.Lhs {
						if id, is := lhs.(*ast.Ident); is {
							made[id.Name] = y.Pos()
						}
					}
				} else {
					for _, lhs := range y.Lhs {
						if id, is := lhs.(*ast.Ident); is {
							delete(made, id.Name)
						}
					}
				}
			case *ast.BlockStmt:
				walk(y.List)
			case *ast.IfStmt:
				walk(y.Body.List)
				if blk, is := y.Else.(*ast.BlockStmt); is {
					walk(blk.List)
				} else if y.Else != nil {
					walk([]ast.Stmt{y.Else})
				}
			}
		}
	}
	walk(md.Decl.Body.List)
	return made
}

// --- the walk of one loop over a kept list ---

type loopClass int

const (
	loopNone loopClass = iota
	loopNotify
	loopScan
)

// every use of the kept item stands in a bare statement call on it, or is handed to such a call
// of a local object; an identity walk compares the item and calls nothing of it.
type loopFacts struct {
	item   string
	notify bool
	scan   bool
	calls  int
	method string
	at     token.Pos
	uses   int
	handed map[string]bool
}

func newLoopFacts(item string) *loopFacts {
	return &loopFacts{item: item, notify: true, scan: true, handed: map[string]bool{}}
}

// ctx: 0 an identity against nil, 1 an identity against a value, 2 handed to a local's call, 3 anything else.
func (lf *loopFacts) use(ctx int) {
	lf.uses++
	switch ctx {
	case 0:
	case 1:
		lf.notify = false
	case 2:
		lf.scan = false
	default:
		lf.notify = false
		lf.scan = false
	}
}

func (lf *loopFacts) expr(e ast.Expr, ctx int) {
	if e == nil {
		return
	}
	switch x := reader.UnwrapParen(e).(type) {
	case *ast.Ident:
		if x.Name == lf.item {
			lf.use(ctx)
			return
		}
		if ctx == 2 && x.Name != "_" {
			lf.handed[x.Name] = true
		}
	case *ast.SelectorExpr:
		lf.expr(x.X, 3) // whatever stands before the dot is taken for its data
	case *ast.CallExpr:
		lf.expr(x.Fun, 3)
		for _, arg := range x.Args {
			lf.expr(arg, 3)
		}
	case *ast.BinaryExpr:
		if x.Op == token.EQL || x.Op == token.NEQ {
			lf.expr(x.X, oneOf(x.Y))
			lf.expr(x.Y, oneOf(x.X))
			return
		}
		lf.expr(x.X, 3)
		lf.expr(x.Y, 3)
	case *ast.IndexExpr:
		lf.expr(x.X, 3)
		lf.expr(x.Index, 3)
	case *ast.IndexListExpr:
		lf.expr(x.X, 3)
	case *ast.SliceExpr:
		lf.expr(x.X, 3)
	case *ast.UnaryExpr:
		lf.expr(x.X, ctx)
	case *ast.StarExpr:
		lf.expr(x.X, 3)
	case *ast.ParenExpr:
		lf.expr(x.X, ctx)
	case *ast.Ellipsis:
		lf.expr(x.Elt, 3)
	case *ast.CompositeLit:
		for _, el := range x.Elts {
			lf.expr(el, 3)
		}
	case *ast.KeyValueExpr:
		lf.expr(x.Key, 3)
		lf.expr(x.Value, 3)
	case *ast.FuncLit:
		if x.Body != nil {
			for _, st := range x.Body.List {
				lf.other(st) // a closure that keeps the callback is not a call of it
			}
		}
	}
}

func oneOf(other ast.Expr) int {
	if isNilExpr(other) {
		return 0
	}
	if id, ok := reader.UnwrapParen(other).(*ast.Ident); ok && id.Name != "_" {
		return 1
	}
	return 3
}

func (lf *loopFacts) stmts(list []ast.Stmt) {
	for _, st := range list {
		switch x := st.(type) {
		case *ast.ExprStmt:
			call, ok := x.X.(*ast.CallExpr)
			if !ok {
				lf.expr(x.X, 3)
				continue
			}
			isItem := false
			if sel, is := reader.UnwrapParen(call.Fun).(*ast.SelectorExpr); is {
				if id, is := reader.UnwrapParen(sel.X).(*ast.Ident); is && id.Name == lf.item {
					lf.calls++
					if lf.method == "" {
						lf.method = sel.Sel.Name
					}
					if lf.at == token.NoPos {
						lf.at = call.Pos()
					}
					isItem = true
				} else {
					lf.expr(sel.X, 3)
				}
			} else if id, is := reader.UnwrapParen(call.Fun).(*ast.Ident); is && id.Name == lf.item {
				lf.calls++
				if lf.at == token.NoPos {
					lf.at = call.Pos()
				}
				isItem = true
			} else {
				lf.expr(call.Fun, 3)
			}
			ctx := 3
			if isItem {
				// a call on the kept one hands its arguments over: remember the names for the build check
				for _, arg := range call.Args {
					ast.Inspect(arg, func(n ast.Node) bool {
						if id, ok := n.(*ast.Ident); ok && id.Name != lf.item && id.Name != "_" {
							lf.handed[id.Name] = true
						}
						return true
					})
				}
			} else if localReceiver(call) {
				ctx = 2 // the kept one is handed to a local object: a notice, not a read
			}
			for _, arg := range call.Args {
				lf.expr(arg, ctx)
			}
		case *ast.IfStmt:
			onlyBranch := len(x.Body.List) == 1
			if b, is := reader.UnwrapParen(x.Cond).(*ast.BinaryExpr); is && (b.Op == token.EQL || b.Op == token.NEQ) {
				lItem := isItemIdent(b.X, lf.item)
				rItem := isItemIdent(b.Y, lf.item)
				other := b.X
				if lItem {
					other = b.Y
				}
				if lItem != rItem && (isNilExpr(other) || isIdentExpr(other)) {
					if !isNilExpr(other) {
						lf.uses++
						lf.notify = false // a walk that answers only some of them filters, it does not notify
					} else if br, is := x.Body.List[0].(*ast.BranchStmt); onlyBranch && is && br.Tok == token.CONTINUE {
						lf.stmts(x.Body.List)
						continue // `if v == nil { continue }` skips a hole and still calls the rest
					}
				} else {
					lf.expr(x.Cond, 3)
				}
			} else {
				lf.expr(x.Cond, 3) // an answer of the kept one decides the way: a chain, not a notice
			}
			lf.stmts(x.Body.List)
			if blk, is := x.Else.(*ast.BlockStmt); is {
				lf.stmts(blk.List)
			} else if x.Else != nil {
				lf.stmts([]ast.Stmt{x.Else})
			}
		case *ast.ReturnStmt:
			lf.notify = false
			for _, res := range x.Results {
				lf.expr(res, 3)
			}
		case *ast.BranchStmt:
			lf.notify = false // the walk stops before all of them
		case *ast.BlockStmt:
			lf.stmts(x.List)
		default:
			lf.other(st) // any other statement taking the item out reads it
		}
	}
}

// other scans a statement the walk does not shape line by line: any use of the kept item kills it.
func (lf *loopFacts) other(n ast.Node) {
	ast.Inspect(n, func(x ast.Node) bool {
		if id, ok := x.(*ast.Ident); ok && id.Name == lf.item {
			lf.use(3)
		}
		return true
	})
}

func isItemIdent(e ast.Expr, item string) bool {
	id, ok := reader.UnwrapParen(e).(*ast.Ident)
	return ok && id.Name == item
}

func isIdentExpr(e ast.Expr) bool {
	_, ok := reader.UnwrapParen(e).(*ast.Ident)
	return ok
}

// localReceiver says the call goes to a local of the loop: a parameter or a named value,
// never a field of the class, a package or a call — only a plain word counts.
func localReceiver(call *ast.CallExpr) bool {
	sel, ok := reader.UnwrapParen(call.Fun).(*ast.SelectorExpr)
	if !ok {
		return false
	}
	_, is := reader.UnwrapParen(sel.X).(*ast.Ident)
	return is
}

// rangeLoopOf classifies one `for _, item := range list` walk.
func rangeLoopOf(md *reader.MethodInfo, x *ast.RangeStmt, fieldRef func(ast.Expr) (string, bool)) (observerLoop, loopClass) {
	_ = fieldRef
	if x.Body == nil {
		return observerLoop{}, loopNone
	}
	item, ok := x.Value.(*ast.Ident)
	if !ok || item.Name == "_" {
		return observerLoop{}, loopNone
	}
	lf := newLoopFacts(item.Name)
	lf.stmts(x.Body.List)
	return loopOf(lf, md, x.Pos(), x.End())
}

// indexLoopOf classifies one `for i ... { v := list[i]; call on v }` walk over a slice field.
func indexLoopOf(md *reader.MethodInfo, x *ast.ForStmt, fieldRef func(ast.Expr) (string, bool),
	oc *observerClass) (string, observerLoop, ast.Stmt, loopClass) {
	if x.Body == nil || len(x.Body.List) == 0 {
		return "", observerLoop{}, nil, loopNone
	}
	// the loop must take its item out of one field: `v := s.f[i]` or `v := lst[i]`
	field := ""
	item := ""
	var take *ast.AssignStmt
	for _, st := range x.Body.List {
		a, is := st.(*ast.AssignStmt)
		if !is || len(a.Lhs) != 1 || len(a.Rhs) != 1 || a.Tok != token.DEFINE {
			continue
		}
		idx, is := reader.UnwrapParen(a.Rhs[0]).(*ast.IndexExpr)
		if !is {
			continue
		}
		f, ok := fieldRef(idx.X)
		if !ok || !sliceField(oc, f) {
			continue
		}
		id, is := a.Lhs[0].(*ast.Ident)
		if !is || id.Name == "_" {
			continue
		}
		if take != nil {
			return "", observerLoop{}, nil, loopNone // two lists walked: not one notice
		}
		field, item, take = f, id.Name, a
	}
	if take == nil {
		return "", observerLoop{}, nil, loopNone
	}
	lf := newLoopFacts(item)
	for _, st := range x.Body.List {
		if st == ast.Stmt(take) {
			continue
		}
		lf.stmts([]ast.Stmt{st})
	}
	// the take itself reads one entry of the list, which the walk is allowed to do
	loop, kind := loopOf(lf, md, x.Pos(), x.End())
	if kind == loopNotify {
		return field, loop, ast.Stmt(take), loopNotify
	}
	return "", observerLoop{}, nil, loopNone
}

func sliceField(oc *observerClass, field string) bool {
	if _, one := oc.lists[field]; !one {
		return false
	}
	return !oc.maps[field]
}

func loopOf(lf *loopFacts, md *reader.MethodInfo, start, end token.Pos) (observerLoop, loopClass) {
	switch {
	case lf.notify && lf.calls > 0:
		return observerLoop{From: md.From, callPos: lf.at, start: start, end: end,
			enclose: md.Name, called: lf.method, handed: lf.handed}, loopNotify
	case lf.scan && lf.calls == 0 && lf.uses > 0:
		return observerLoop{}, loopScan
	}
	return observerLoop{}, loopNone
}

func builtThing(e ast.Expr) bool {
	switch reader.UnwrapParen(e).(type) {
	case *ast.CompositeLit, *ast.CallExpr, *ast.UnaryExpr:
		return true
	}
	return false
}

// usedAfter says a name stands in the method after a place.
func usedAfter(body *ast.BlockStmt, name string, after token.Pos) bool {
	found := false
	ast.Inspect(body, func(n ast.Node) bool {
		if found || n == nil {
			return false
		}
		if y, ok := n.(*ast.Ident); ok && y.Name == name && y.Pos() > after {
			found = true
			return false
		}
		return true
	})
	return found
}

// findObserverMapTypes: a named map type of lists, e.g. `type LevelHooks map[Level][]Hook`,
// whose own methods put a parameter in and walk a list calling every kept one.
func findObserverMapTypes(sg *sign) {
	for _, t := range sg.S.Types {
		mt, ok := t.Spec.Type.(*ast.MapType)
		if !ok {
			continue
		}
		elt, ok := sliceOf(mt.Value)
		if !ok {
			continue
		}
		switch sg.KindOf(elt, t.From, 0) {
		case reader.KindObject, reader.KindInterface, reader.KindFunc:
		default:
			continue
		}
		puts := false
		var notify *reader.MethodInfo
		var notifyPos token.Pos
		read := false
		for i := range sg.Methods[t] {
			md := &sg.Methods[t][i]
			if md.Decl.Body == nil || md.Recv == "" {
				continue
			}
			for _, st := range reader.FlattenStmts(md.Decl.Body) {
				switch x := st.(type) {
				case *ast.AssignStmt:
					if len(x.Lhs) != 1 || len(x.Rhs) != 1 {
						continue
					}
					idx, ok := reader.UnwrapParen(x.Lhs[0]).(*ast.IndexExpr)
					if !ok || !isRecvIndex(idx, md.Recv) {
						continue
					}
					if call, ok := reader.UnwrapParen(x.Rhs[0]).(*ast.CallExpr); ok && isAppend(call) {
						params := reader.ParamsOf(md.Decl)
						for _, arg := range call.Args[1:] {
							if id, ok := reader.UnwrapParen(arg).(*ast.Ident); ok && params[id.Name] {
								puts = true
							}
						}
					}
				case *ast.ReturnStmt:
					for _, res := range x.Results {
						if idx, ok := reader.UnwrapParen(res).(*ast.IndexExpr); ok && isRecvIndex(idx, md.Recv) {
							read = true
						}
					}
				}
			}
			if notify == nil {
				for _, st := range reader.FlattenStmts(md.Decl.Body) {
					if rs, ok := st.(*ast.RangeStmt); ok {
						if idx, ok := reader.UnwrapParen(rs.X).(*ast.IndexExpr); ok && isRecvIndex(idx, md.Recv) {
							if item, ok := rs.Value.(*ast.Ident); ok && item.Name != "_" {
								if pos, ok := mapTypeNotifyCall(rs.Body, item.Name); ok {
									notify, notifyPos = md, pos
								}
							}
						}
					}
				}
			}
		}
		if !puts || notify == nil || read {
			continue
		}
		parts := []string{t.Name}
		if iface := sg.InterfaceOf(elt, t.From); iface != nil {
			parts = append(parts, sg.BelowTypes(iface)...)
		}
		sg.add(t.Name, "observer", t.Name, notify.From.Rel, sg.S.Line(notifyPos), parts)
	}
}

func isRecvIndex(idx *ast.IndexExpr, recv string) bool {
	sel, ok := reader.UnwrapParen(idx.X).(*ast.SelectorExpr)
	if ok {
		_ = sel
		return false
	}
	id, ok := reader.UnwrapParen(idx.X).(*ast.Ident)
	return ok && id.Name == recv
}

// mapTypeNotifyCall says a loop body calls every kept one: as a statement, or in an
// if condition taking the answer. Other uses of the item keep it a gather.
func mapTypeNotifyCall(body *ast.BlockStmt, item string) (token.Pos, bool) {
	called := false
	var pos token.Pos
	for _, st := range reader.FlattenStmts(body) {
		switch x := st.(type) {
		case *ast.ExprStmt:
			if call, ok := reader.UnwrapParen(x.X).(*ast.CallExpr); ok {
				if sel, ok := reader.UnwrapParen(call.Fun).(*ast.SelectorExpr); ok {
					if id, ok := reader.UnwrapParen(sel.X).(*ast.Ident); ok && id.Name == item {
						called, pos = true, call.Pos()
					}
				}
				if id, ok := reader.UnwrapParen(call.Fun).(*ast.Ident); ok && id.Name == item {
					called, pos = true, call.Pos()
				}
			}
		case *ast.IfStmt:
			ast.Inspect(x.Init, func(n ast.Node) bool {
				if call, ok := n.(*ast.CallExpr); ok {
					if sel, ok := reader.UnwrapParen(call.Fun).(*ast.SelectorExpr); ok {
						if id, ok := reader.UnwrapParen(sel.X).(*ast.Ident); ok && id.Name == item {
							called, pos = true, call.Pos()
						}
					}
				}
				return true
			})
		}
	}
	if !called {
		return 0, false
	}
	// the item is used only in the call: no other SelectorExpr or Ident of the item
	uses := 0
	ast.Inspect(body, func(n ast.Node) bool {
		switch x := n.(type) {
		case *ast.SelectorExpr:
			if id, ok := reader.UnwrapParen(x.X).(*ast.Ident); ok && id.Name == item {
				uses++
			}
		case *ast.CallExpr:
			if id, ok := reader.UnwrapParen(x.Fun).(*ast.Ident); ok && id.Name == item {
				uses++
			}
		}
		return true
	})
	return pos, uses == 1
}

// findObserverSingleFunc: a class keeps one function, a method hands it a parameter, and
// another method calls it from inside a loop.
func findObserverSingleFunc(sg *sign) {
	for _, t := range sg.Structs {
		if sg.S.Records[t.Name] == nil {
			continue
		}
		for _, f := range sg.Fields[t] {
			if f.Embedded || sg.KindOf(f.Typ, f.From, 0) != reader.KindFunc {
				continue
			}
			put, call := false, false
			var callMd *reader.MethodInfo
			var callPos token.Pos
			for i := range sg.Methods[t] {
				md := &sg.Methods[t][i]
				if md.Decl.Body == nil || md.Recv == "" {
					continue
				}
				params := reader.ParamsOf(md.Decl)
				for _, st := range reader.FlattenStmts(md.Decl.Body) {
					if a, ok := st.(*ast.AssignStmt); ok && len(a.Lhs) == 1 && len(a.Rhs) == 1 {
						if sel, ok := reader.UnwrapParen(a.Lhs[0]).(*ast.SelectorExpr); ok {
							if id, ok := reader.UnwrapParen(sel.X).(*ast.Ident); ok && id.Name == md.Recv && sel.Sel.Name == f.Name {
								if id, ok := reader.UnwrapParen(a.Rhs[0]).(*ast.Ident); ok && params[id.Name] {
									put = true
								}
							}
						}
					}
				}
				if !call {
					ast.Inspect(md.Decl.Body, func(n ast.Node) bool {
						var body *ast.BlockStmt
						switch x := n.(type) {
						case *ast.ForStmt:
							if x.Init == nil && x.Cond == nil && x.Post == nil {
								body = x.Body // an open loop, called on every turn
							}
						case *ast.RangeStmt:
							body = x.Body
						}
						if body == nil {
							return true
						}
						ast.Inspect(body, func(m ast.Node) bool {
							if ce, ok := m.(*ast.CallExpr); ok {
								if sel, ok := reader.UnwrapParen(ce.Fun).(*ast.SelectorExpr); ok {
									if id, ok := reader.UnwrapParen(sel.X).(*ast.Ident); ok && id.Name == md.Recv && sel.Sel.Name == f.Name {
										call, callMd, callPos = true, md, ce.Pos()
										return false
									}
								}
							}
							return true
						})
						return !call
					})
				}
			}
			if put && call {
				sg.add(t.Name, "observer", t.Name, callMd.From.Rel, sg.S.Line(callPos), []string{t.Name})
				break
			}
		}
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

// HeldKey names the type of one kept thing: the innermost element behind slices, maps and pointers.
func heldKey(sg *sign, e ast.Expr, from *reader.Source) string {
	for {
		e = reader.UnwrapParen(e)
		if elt, ok := sliceOf(e); ok {
			e = elt
			continue
		}
		if _, val, ok := reader.MapOf(e); ok {
			e = val
			continue
		}
		if star, ok := e.(*ast.StarExpr); ok {
			e = reader.UnwrapParen(star.X)
			continue
		}
		break
	}
	if one := sg.TypeInfoOf(e, from); one != nil {
		return one.Name
	}
	return sg.ExprText(e)
}

// sliceOf gives the element type of a slice field.
func sliceOf(e ast.Expr) (elt ast.Expr, ok bool) {
	a, is := reader.UnwrapParen(e).(*ast.ArrayType)
	if !is || a.Len != nil {
		return nil, false
	}
	return a.Elt, true
}
