package main

import (
	"os"
	"path/filepath"
	"reflect"
	"sort"
	"strings"
	"testing"

	"lekalo14/analyzer/golang/reader"
)

type group = reader.Group

func scanned(t *testing.T, files map[string]string) (map[string]*reader.Record, []string) {
	t.Helper()
	root := t.TempDir()
	files["go.mod"] = "module example.com/shop\n"
	for name, text := range files {
		full := filepath.Join(root, name)
		if err := os.MkdirAll(filepath.Dir(full), 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(full, []byte(text), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	project := reader.Read(root, []string{"."})
	project.Run(allSigns())
	at := map[string]*reader.Record{}
	for _, one := range project.Records {
		at[one.Name] = one
	}
	return at, project.Bad
}

func same(t *testing.T, got, want any) {
	t.Helper()
	if !reflect.DeepEqual(got, want) {
		t.Errorf("got %v, want %v", got, want)
	}
}

func signsOf(t *testing.T, files map[string]string, kind string) []group {
	t.Helper()
	_, bad := scanned(t, files)
	same(t, len(bad), 0)
	var out []group
	for _, list := range reader.GroupsByRecord {
		for _, one := range list {
			if one.Kind == kind {
				out = append(out, one)
			}
		}
	}
	sort.Slice(out, func(i, j int) bool {
		if out[i].Name != out[j].Name {
			return out[i].Name < out[j].Name
		}
		return strings.Join(out[i].Parts, ",") < strings.Join(out[j].Parts, ",")
	})
	return out
}

func oneSign(t *testing.T, files map[string]string, kind, name string, parts []string) {
	t.Helper()
	got := signsOf(t, files, kind)
	same(t, len(got), 1)
	same(t, got[0].Name, name)
	same(t, got[0].Parts, parts)
}

func noSign(t *testing.T, files map[string]string, kind string) {
	t.Helper()
	same(t, len(signsOf(t, files, kind)), 0)
}

const wrapperSource = `package a

type Handler interface {
	ServeHTTP(w int, r string)
}

type Auth struct {
	next Handler
}

func (a *Auth) ServeHTTP(w int, r string) {
	a.next.ServeHTTP(w, r)
}

type Log struct {
	next Handler
}

func (l *Log) ServeHTTP(w int, r string) {
	l.next.ServeHTTP(w, r)
}
`

func TestAWrappersThatAlwaysPassAreDecorators(t *testing.T) {
	oneSign(t, map[string]string{"a.go": wrapperSource}, "decorator", "a.Handler", []string{"a.Auth", "a.Log"})
}

func TestAWrapperThatRefusesIsAProxy(t *testing.T) {
	src := `package a

type Handler interface {
	ServeHTTP(w int, r string)
}

type Guard struct {
	next Handler
}

func (g *Guard) ServeHTTP(w int, r string) {
	if r == "no" {
		return
	}
	g.next.ServeHTTP(w, r)
}
`
	oneSign(t, map[string]string{"a.go": src}, "proxy", "a.Handler", []string{"a.Guard"})
}

func TestAWrapperThatDecidesWhetherToPassIsAChain(t *testing.T) {
	src := `package a

type Handler interface {
	ServeHTTP(w int, r string)
}

type Chain struct {
	next Handler
}

func (c *Chain) ServeHTTP(w int, r string) {
	if c.next != nil {
		c.next.ServeHTTP(w, r)
	} else {
		w = 0
	}
}
`
	oneSign(t, map[string]string{"a.go": src}, "chain_of_responsibility", "a.Handler", []string{"a.Chain"})
}

func TestAWrapperNeedsTheWholeContractAndAnInterfaceField(t *testing.T) {
	noField := `package a

type Handler interface {
	ServeHTTP(w int, r string)
}

type Auth struct {
	next *Auth
}

func (a *Auth) ServeHTTP(w int, r string) {
	a.next.ServeHTTP(w, r)
}
`
	noSign(t, map[string]string{"a.go": noField}, "decorator")
	noSign(t, map[string]string{"a.go": noField}, "proxy")
	noSign(t, map[string]string{"a.go": noField}, "chain_of_responsibility")

	notWhole := `package a

type Handler interface {
	ServeHTTP(w int, r string)
	Close()
}

type Auth struct {
	next Handler
}

func (a *Auth) ServeHTTP(w int, r string) {
	a.next.ServeHTTP(w, r)
}
`
	noSign(t, map[string]string{"a.go": notWhole}, "decorator")
	noSign(t, map[string]string{"a.go": notWhole}, "proxy")
	noSign(t, map[string]string{"a.go": notWhole}, "chain_of_responsibility")

	otherMethod := `package a

type Handler interface {
	ServeHTTP(w int, r string)
}

type Auth struct {
	next Handler
}

func (a *Auth) ServeHTTP(w int, r string) {
	a.next.Other(w, r)
}
`
	noSign(t, map[string]string{"a.go": otherMethod}, "decorator")
	noSign(t, map[string]string{"a.go": otherMethod}, "proxy")
	noSign(t, map[string]string{"a.go": otherMethod}, "chain_of_responsibility")
}

func middlewareSource(count int) string {
	body := `package a

import "net/http"

`
	for _, name := range []string{"A", "B", "C"}[:count] {
		body += `func ` + name + `(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		next.ServeHTTP(w, r)
	})
}

`
	}
	return body
}

func TestThreeMiddlewareFunctionsAreDecorators(t *testing.T) {
	oneSign(t, map[string]string{"a.go": middlewareSource(3)}, "decorator", "net/http.Handler", []string{"a.A", "a.B", "a.C"})
}

func TestTwoMiddlewareFunctionsAreNotEnough(t *testing.T) {
	noSign(t, map[string]string{"a.go": middlewareSource(2)}, "decorator")
}

func TestMiddlewareMustCallTheNextHandler(t *testing.T) {
	src := `package a

import "net/http"

func A(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {})
}

func B(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {})
}

func C(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {})
}
`
	noSign(t, map[string]string{"a.go": src}, "decorator")
}

func TestMiddlewareOfDifferentTypesDoNotAddUp(t *testing.T) {
	src := `package a

import "net/http"

type Other func(http.Handler) http.Handler

func A(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { next.ServeHTTP(w, r) })
}

func B(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { next.ServeHTTP(w, r) })
}

func C(next Other) Other {
	return func(w http.Handler) http.Handler { next(w); return w }
}
`
	noSign(t, map[string]string{"a.go": src}, "decorator")
}

func TestMiddlewareThroughALocalHandlerIsADecorator(t *testing.T) {
	src := `package a

import "net/http"

func A(next http.Handler) http.Handler {
	fn := func(w http.ResponseWriter, r *http.Request) { next.ServeHTTP(w, r) }
	return http.HandlerFunc(fn)
}

func B(next http.Handler) http.Handler {
	var fn = func(w http.ResponseWriter, r *http.Request) { next.ServeHTTP(w, r) }
	return http.HandlerFunc(fn)
}

func C(next http.Handler) http.Handler {
	fn := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { next.ServeHTTP(w, r) })
	return fn
}
`
	oneSign(t, map[string]string{"a.go": src}, "decorator", "net/http.Handler", []string{"a.A", "a.B", "a.C"})
}

func TestMiddlewareDoesNotCountAShadowedNext(t *testing.T) {
	shadowed := `package a

import "net/http"

func A(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		next := http.NotFoundHandler()
		next.ServeHTTP(w, r)
	})
}

func B(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		next := http.NotFoundHandler()
		next.ServeHTTP(w, r)
	})
}

func C(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		next := http.NotFoundHandler()
		next.ServeHTTP(w, r)
	})
}
`
	noSign(t, map[string]string{"a.go": shadowed}, "decorator")

	reassigned := `package a

import "net/http"

func A(next http.Handler) http.Handler {
	next = http.NotFoundHandler()
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { next.ServeHTTP(w, r) })
}

func B(next http.Handler) http.Handler {
	next = http.NotFoundHandler()
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { next.ServeHTTP(w, r) })
}

func C(next http.Handler) http.Handler {
	next = http.NotFoundHandler()
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { next.ServeHTTP(w, r) })
}
`
	noSign(t, map[string]string{"a.go": reassigned}, "decorator")
}

func TestAStructThatWalksItsChildrenIsAComposite(t *testing.T) {
	src := `package a

type Node interface {
	Walk()
}

type Leaf struct{}

func (l *Leaf) Walk() {}

type Group struct {
	children []Node
}

func (g *Group) Walk() {
	for _, c := range g.children {
		c.Walk()
	}
}
`
	oneSign(t, map[string]string{"a.go": src}, "composite", "a.Node", []string{"a.Group"})
}

func TestACompositeNeedsASliceOfTheContractAndACall(t *testing.T) {
	noCall := `package a

type Node interface {
	Walk()
}

type Group struct {
	children []Node
}

func (g *Group) Walk() {}
`
	noSign(t, map[string]string{"a.go": noCall}, "composite")

	otherMethod := `package a

type Node interface {
	Walk()
}

type Group struct {
	children []Node
}

func (g *Group) Walk() {
	for _, c := range g.children {
		c.Other()
	}
}
`
	noSign(t, map[string]string{"a.go": otherMethod}, "composite")

	concrete := `package a

type Node interface {
	Walk()
}

type Leaf struct{}

func (l *Leaf) Walk() {}

type Group struct {
	children []*Leaf
}

func (g *Group) Walk() {
	for _, c := range g.children {
		c.Walk()
	}
}
`
	noSign(t, map[string]string{"a.go": concrete}, "composite")
}

func TestAPackageVariableMadeOnceIsASingleton(t *testing.T) {
	src := `package a

import "sync"

type Config struct{}

var instance *Config
var once sync.Once

func Get() *Config {
	once.Do(func() {
		instance = &Config{}
	})
	return instance
}
`
	oneSign(t, map[string]string{"a.go": src}, "singleton", "a.Config", []string{"a.Config"})
}

func TestASingletonNeedsOneMakerAndOneGiver(t *testing.T) {
	noOnce := `package a

type Config struct{}

var instance *Config

func Get() *Config {
	if instance == nil {
		instance = &Config{}
	}
	return instance
}
`
	noSign(t, map[string]string{"a.go": noOnce}, "singleton")

	twoGivers := `package a

import "sync"

type Config struct{}

var instance *Config
var once sync.Once

func Get() *Config {
	once.Do(func() { instance = &Config{} })
	return instance
}

func Peek() *Config {
	return instance
}
`
	noSign(t, map[string]string{"a.go": twoGivers}, "singleton")

	madeOutside := `package a

import "sync"

type Config struct{}

var instance *Config
var once sync.Once

func Get() *Config {
	instance = &Config{}
	return instance
}
`
	noSign(t, map[string]string{"a.go": madeOutside}, "singleton")
}

func TestAnIteratorWalksItsItemsInAForLoop(t *testing.T) {
	src := `package a

type Iter struct {
	items []int
	i     int
}

func (it *Iter) Next() bool {
	if it.i >= len(it.items) {
		return false
	}
	it.i++
	return true
}

func (it *Iter) Value() int {
	return it.items[it.i-1]
}

func use(it *Iter) {
	for it.Next() {
		_ = it.Value()
	}
}
`
	oneSign(t, map[string]string{"a.go": src}, "iterator", "a.Iter", []string{"a.Iter"})
}

func TestAMethodReturningIterSeqIsAnIterator(t *testing.T) {
	src := `package a

import "iter"

type Store struct{}

func (s *Store) All() iter.Seq[int] {
	return func(yield func(int) bool) {}
}
`
	oneSign(t, map[string]string{"a.go": src}, "iterator", "a.Store", []string{"a.Store"})
}

func TestAnIteratorNeedsNextAValueAndALoop(t *testing.T) {
	noValue := `package a

type Iter struct {
	items []int
	i     int
}

func (it *Iter) Next() bool {
	it.i++
	return it.i < len(it.items)
}

func use(it *Iter) {
	for it.Next() {
		_ = it
	}
}
`
	noSign(t, map[string]string{"a.go": noValue}, "iterator")

	noLoop := `package a

type Iter struct {
	items []int
	i     int
}

func (it *Iter) Next() bool {
	it.i++
	return it.i < len(it.items)
}

func (it *Iter) Value() int {
	return it.items[it.i-1]
}
`
	noSign(t, map[string]string{"a.go": noLoop}, "iterator")

	otherValue := `package a

type Iter struct {
	items []int
	i     int
}

func (it *Iter) Next() bool {
	it.i++
	return it.i < len(it.items)
}

func (it *Iter) Value() int {
	return it.items[it.i-1]
}

func use(it *Iter) {
	for it.Next() {
		_ = it.Other()
	}
}
`
	noSign(t, map[string]string{"a.go": otherValue}, "iterator")

	notSeq := `package a

type Store struct{}

func (s *Store) All() []int {
	return nil
}
`
	noSign(t, map[string]string{"a.go": notSeq}, "iterator")
}

func TestATableOfConstructorsTakenByKeyIsAStrategy(t *testing.T) {
	src := `package a

type Shape interface {
	Area() int
}

type Circle struct{}

func (c *Circle) Area() int { return 1 }

type Square struct{}

func (s *Square) Area() int { return 2 }

type Tri struct{}

func (t *Tri) Area() int { return 3 }

func NewCircle() Shape { return &Circle{} }
func NewSquare() Shape { return &Square{} }
func NewTri() Shape    { return &Tri{} }

var makers = map[string]func() Shape{
	"circle": NewCircle,
	"square": NewSquare,
	"tri":    NewTri,
}

func Make(kind string) Shape {
	return makers[kind]()
}
`
	oneSign(t, map[string]string{"a.go": src}, "strategy", "a.makers", []string{"a.NewCircle", "a.NewSquare", "a.NewTri"})
}

func TestAStrategyNeedsAKeyAndThreeKnownFunctions(t *testing.T) {
	fixed := `package a

type Shape interface{ Area() int }

type Circle struct{}
func (c *Circle) Area() int { return 1 }
type Square struct{}
func (s *Square) Area() int { return 2 }
type Tri struct{}
func (t *Tri) Area() int { return 3 }

func NewCircle() Shape { return &Circle{} }
func NewSquare() Shape { return &Square{} }
func NewTri() Shape    { return &Tri{} }

var makers = map[string]func() Shape{
	"circle": NewCircle,
	"square": NewSquare,
	"tri":    NewTri,
}

func Make() Shape {
	return makers["circle"]()
}
`
	noSign(t, map[string]string{"a.go": fixed}, "strategy")

	two := `package a

type Shape interface{ Area() int }

func NewCircle() Shape { return nil }
func NewSquare() Shape { return nil }

var makers = map[string]func() Shape{
	"circle": NewCircle,
	"square": NewSquare,
}

func Make(kind string) Shape {
	return makers[kind]()
}
`
	noSign(t, map[string]string{"a.go": two}, "strategy")

	notCalled := `package a

type Shape interface{ Area() int }

func NewCircle() Shape { return nil }
func NewSquare() Shape { return nil }
func NewTri() Shape    { return nil }

var makers = map[string]func() Shape{
	"circle": NewCircle,
	"square": NewSquare,
	"tri":    NewTri,
}
`
	noSign(t, map[string]string{"a.go": notCalled}, "strategy")

	notFunctions := `package a

var makers = map[string]int{
	"circle": 1,
	"square": 2,
	"tri":    3,
}

func Make(kind string) int {
	return makers[kind]
}
`
	noSign(t, map[string]string{"a.go": notFunctions}, "strategy")

	bySwitch := `package a

type Shape interface{ Area() int }

func NewCircle() Shape { return nil }
func NewSquare() Shape { return nil }
func NewTri() Shape    { return nil }

func Make(kind string) Shape {
	switch kind {
	case "circle":
		return NewCircle()
	case "square":
		return NewSquare()
	default:
		return NewTri()
	}
}
`
	noSign(t, map[string]string{"a.go": bySwitch}, "strategy")
}

func TestThreeStepsOnTheSameDataArePipes(t *testing.T) {
	src := `package a

func trim(x string) string { return x }
func lower(x string) string { return x }
func dedup(x string) string { return x }

func clean(x string) string {
	x = trim(x)
	x = lower(x)
	x = dedup(x)
	return x
}
`
	oneSign(t, map[string]string{"a.go": src}, "pipes_and_filters", "a.clean", []string{"a.dedup", "a.lower", "a.trim"})
}

func TestNestedStepsOnTheSameDataArePipes(t *testing.T) {
	src := `package a

func trim(x string) string { return x }
func lower(x string) string { return x }
func dedup(x string) string { return x }

func clean(x string) string {
	x = dedup(lower(trim(x)))
	return x
}
`
	oneSign(t, map[string]string{"a.go": src}, "pipes_and_filters", "a.clean", []string{"a.dedup", "a.lower", "a.trim"})
}

func TestReturnAndSideEffectCallsAreNotPipes(t *testing.T) {
	src := `package a

func mark(x int) {}
func read(x int) int { return x }
func write(x int) int { return x }

func clean(x int) int {
	mark(x)
	return read(write(x))
}
`
	noSign(t, map[string]string{"a.go": src}, "pipes_and_filters")
}

func TestPipesNeedThreeStepsOnTheSameVariable(t *testing.T) {
	two := `package a

func trim(x string) string { return x }
func lower(x string) string { return x }

func clean(x string) string {
	x = trim(x)
	x = lower(x)
	return x
}
`
	noSign(t, map[string]string{"a.go": two}, "pipes_and_filters")

	otherVariables := `package a

func trim(x string) string { return x }
func lower(x string) string { return x }
func dedup(x string) string { return x }

func clean(x string) string {
	y := trim(x)
	z := lower(y)
	w := dedup(z)
	return w
}
`
	noSign(t, map[string]string{"a.go": otherVariables}, "pipes_and_filters")

	branching := `package a

func trim(x string) string { return x }
func lower(x string) string { return x }
func dedup(x string) string { return x }

func clean(x string, yes bool) string {
	if yes {
		x = trim(x)
	} else {
		x = lower(x)
	}
	x = dedup(x)
	return x
}
`
	noSign(t, map[string]string{"a.go": branching}, "pipes_and_filters")
}

func channelStageSource(home string) string {
	return `package a

func A(in <-chan int) <-chan int { return in }
func B(in <-chan int) <-chan int { return in }
func C(in <-chan int) <-chan int { return in }

` + home
}

func TestChannelStagesChainedInAFunctionArePipes(t *testing.T) {
	src := channelStageSource(`func run(in <-chan int) []int {
	a := A(in)
	b := B(a)
	c := C(b)
	var out []int
	for v := range c {
		out = append(out, v)
	}
	return out
}
`)
	oneSign(t, map[string]string{"a.go": src}, "pipes_and_filters", "a.run", []string{"a.A", "a.B", "a.C"})
}

func TestChannelStagesThatCallEachOtherArePipes(t *testing.T) {
	src := `package a

func A(in <-chan int) <-chan int { return B(in) }
func B(in <-chan int) <-chan int { return C(in) }
func C(in <-chan int) <-chan int { return in }
`
	oneSign(t, map[string]string{"a.go": src}, "pipes_and_filters", "a.A", []string{"a.A", "a.B", "a.C"})
}

func TestChannelStagesNeedThreeOfTheSameDataAndAChain(t *testing.T) {
	noHome := channelStageSource(`func run(in <-chan int) []int {
	var out []int
	for v := range in {
		out = append(out, v)
	}
	return out
}
`)
	noSign(t, map[string]string{"a.go": noHome}, "pipes_and_filters")

	twoStages := `package a

func A(in <-chan int) <-chan int { return in }
func B(in <-chan int) <-chan int { return in }

func run(in <-chan int) []int {
	a := A(in)
	b := B(a)
	_ = b
	return nil
}
`
	noSign(t, map[string]string{"a.go": twoStages}, "pipes_and_filters")

	differentData := `package a

func A(in <-chan int) <-chan int { return in }
func B(in <-chan int) <-chan int { return in }
func C(in <-chan int) <-chan int { return in }

func run(in <-chan int) []int {
	a := A(in)
	b := B(in)
	c := C(in)
	_, _, _ = a, b, c
	return nil
}
`
	noSign(t, map[string]string{"a.go": differentData}, "pipes_and_filters")

	notChained := `package a

func A(in <-chan int) <-chan int { return B(make(chan int)) }
func B(in <-chan int) <-chan int { return C(in) }
func C(in <-chan int) <-chan int { return in }
`
	noSign(t, map[string]string{"a.go": notChained}, "pipes_and_filters")
}

func TestAStructThatHandsItselfToAVisitorIsAVisitor(t *testing.T) {
	src := `package a

type Visitor interface {
	VisitNode(n *Node)
}

type Node struct{}

func (n *Node) Accept(v Visitor) {
	v.VisitNode(n)
}
`
	oneSign(t, map[string]string{"a.go": src}, "visitor", "a.Node", []string{"a.Node"})
}

func TestAVisitorNeedsAParameterAndTheReceiver(t *testing.T) {
	other := `package a

type Visitor interface {
	VisitNode(n *Node)
}

type Node struct {
	child *Node
}

func (n *Node) Accept(v Visitor) {
	v.VisitNode(n.child)
}
`
	noSign(t, map[string]string{"a.go": other}, "visitor")

	fieldVisitor := `package a

type Visitor interface {
	VisitNode(n *Node)
}

type Node struct {
	visitor Visitor
}

func (n *Node) Accept() {
	n.visitor.VisitNode(n)
}
`
	noSign(t, map[string]string{"a.go": fieldVisitor}, "visitor")

	otherMethod := `package a

type Visitor interface {
	VisitNode(n *Node)
}

type Node struct{}

func (n *Node) Accept(v Visitor) {
	v.Other(n)
}
`
	noSign(t, map[string]string{"a.go": otherMethod}, "visitor")
}

func TestAContextThatMovesBetweenStatesIsAState(t *testing.T) {
	src := `package a

type State interface {
	Handle(c *Context)
}

type A struct{}

func (a *A) Handle(c *Context) {
	c.state = &B{}
}

type B struct{}

func (b *B) Handle(c *Context) {
	c.state = &C{}
}

type C struct{}

func (c *C) Handle(c *Context) {
	c.state = &A{}
}

type Context struct {
	state State
}
`
	oneSign(t, map[string]string{"a.go": src}, "state", "a.State", []string{"a.A", "a.B", "a.C"})
}

func TestAStateNeedsThreeStatesThatMoveTheContext(t *testing.T) {
	twoStates := `package a

type State interface {
	Handle(c *Context)
}

type A struct{}

func (a *A) Handle(c *Context) {
	c.state = &B{}
}

type B struct{}

func (b *B) Handle(c *Context) {
	c.state = &A{}
}

type Context struct {
	state State
}
`
	noSign(t, map[string]string{"a.go": twoStates}, "state")

	noMoves := `package a

type State interface {
	Handle(c *Context)
}

type A struct{}
func (a *A) Handle(c *Context) {}

type B struct{}
func (b *B) Handle(c *Context) {}

type C struct{}
func (c *C) Handle(c *Context) {}

type Context struct {
	state State
}
`
	noSign(t, map[string]string{"a.go": noMoves}, "state")

	onlyTwoMove := `package a

type State interface {
	Handle(c *Context)
}

type A struct{}
func (a *A) Handle(c *Context) {
	c.state = &B{}
}

type B struct{}
func (b *B) Handle(c *Context) {
	c.state = &A{}
}

type C struct{}
func (c *C) Handle(c *Context) {}

type Context struct {
	state State
}
`
	noSign(t, map[string]string{"a.go": onlyTwoMove}, "state")

	concreteField := `package a

type State interface {
	Handle(c *Context)
}

type A struct{}
func (a *A) Handle(c *Context) {
	c.state = &B{}
}

type B struct{}
func (b *B) Handle(c *Context) {
	c.state = &A{}
}

type C struct{}
func (c *C) Handle(c *Context) {
	c.state = &A{}
}

type Context struct {
	state *A
}
`
	noSign(t, map[string]string{"a.go": concreteField}, "state")
}

func TestAStateFunctionMachineIsAState(t *testing.T) {
	src := `package a

type stateFn func(*machine) stateFn

type machine struct{}

func start(m *machine) stateFn { return middle }
func middle(m *machine) stateFn { return end }
func end(m *machine) stateFn { return nil }
`
	oneSign(t, map[string]string{"a.go": src}, "state", "a.stateFn", []string{"a.end", "a.middle", "a.start"})
}

func TestAStateFunctionMachineNeedsTheShapeAndThreeFunctions(t *testing.T) {
	two := `package a

type stateFn func(*machine) stateFn

type machine struct{}

func start(m *machine) stateFn { return middle }
func middle(m *machine) stateFn { return nil }
`
	noSign(t, map[string]string{"a.go": two}, "state")

	notSelf := `package a

type stateFn func(*machine) *machine

type machine struct{}

func start(m *machine) *machine { return m }
func middle(m *machine) *machine { return m }
func end(m *machine) *machine { return m }
`
	noSign(t, map[string]string{"a.go": notSelf}, "state")

	notPointer := `package a

type stateFn func(machine) stateFn

type machine struct{}

func start(m machine) stateFn { return middle }
func middle(m machine) stateFn { return end }
func end(m machine) stateFn { return nil }
`
	noSign(t, map[string]string{"a.go": notPointer}, "state")
}
