package observer

import (
	"lekalo14/analyzer/golang/reader"
	"os"
	"path/filepath"
	"reflect"
	"sort"
	"strings"
	"testing"
)

const observerSource = `package a

type Listener interface {
	Notify(event int)
}

type First struct{}

func (f *First) Notify(event int) {}

type Second struct{}

func (s *Second) Notify(event int) {}

type Publisher struct {
	listeners []Listener
}

func (p *Publisher) Add(l Listener) {
	p.listeners = append(p.listeners, l)
}

func (p *Publisher) Send(event int) {
	for _, l := range p.listeners {
		l.Notify(event)
	}
}
`

func TestAListGivenByAMethodAndCalledInALoopIsObserver(t *testing.T) {
	oneSign(t, map[string]string{"a.go": observerSource}, "observer", "a.Publisher",
		[]string{"a.First", "a.Publisher", "a.Second"})
}

func TestAFunctionListIsObserver(t *testing.T) {
	src := `package a

type Bus struct {
	handlers []func(int)
}

func (b *Bus) On(handler func(int)) {
	b.handlers = append(b.handlers, handler)
}

func (b *Bus) Emit(event int) {
	for _, h := range b.handlers {
		h(event)
	}
}
`
	oneSign(t, map[string]string{"a.go": src}, "observer", "a.Bus", []string{"a.Bus"})
}

func TestAMapOfListsIsObserver(t *testing.T) {
	src := `package a

type Handler interface {
	Handle()
}

type Task struct{}

func (t *Task) Handle() {}

type Dispatcher struct {
	byEvent map[string][]Handler
}

func (d *Dispatcher) On(event string, h Handler) {
	d.byEvent[event] = append(d.byEvent[event], h)
}

func (d *Dispatcher) Fire(event string) {
	for _, h := range d.byEvent[event] {
		h.Handle()
	}
}
`
	oneSign(t, map[string]string{"a.go": src}, "observer", "a.Dispatcher", []string{"a.Dispatcher", "a.Task"})
}

func TestALoopOverACopyOfTheListIsObserver(t *testing.T) {
	src := `package a

type Done func()

type Runner struct {
	tasks []Done
}

func (r *Runner) Add(task Done) {
	r.tasks = append(r.tasks, task)
}

func (r *Runner) RunAll() {
	all := r.tasks
	for _, t := range all {
		t()
	}
}
`
	oneSign(t, map[string]string{"a.go": src}, "observer", "a.Runner", []string{"a.Runner"})
}

func TestALoopThatGathersOrStopsIsNotObserver(t *testing.T) {
	for _, loop := range []string{
		`for _, l := range p.listeners { answers = append(answers, l.Notify(event)) }
	var answers []bool`,
		`for _, l := range p.listeners { if l.Notify(event) { return } }`,
		`for _, l := range p.listeners { l.Notify(event); break }`,
		`for _, l := range p.listeners { done := l.Notify(event); _ = done }`,
	} {
		src := `package a

type Listener interface {
	Notify(event int) bool
}

type Publisher struct {
	listeners []Listener
}

func (p *Publisher) Add(l Listener) {
	p.listeners = append(p.listeners, l)
}

func (p *Publisher) Send(event int) {
	` + loop + `
}
`
		noSign(t, map[string]string{"a.go": src}, "observer")
	}
}

func TestACompositeIsNotObserver(t *testing.T) {
	src := `package a

type Node interface {
	Run(x int)
}

type Leaf struct{}

func (l *Leaf) Run(x int) {}

type Group struct {
	children []Node
}

func (g *Group) Add(n Node) {
	g.children = append(g.children, n)
}

func (g *Group) Run(x int) {
	for _, n := range g.children {
		n.Run(x)
	}
}
`
	noSign(t, map[string]string{"a.go": src}, "observer")
}

func TestAPipelineIsNotObserver(t *testing.T) {
	src := `package a

type Step interface {
	Change(x string) string
}

type Chain struct {
	steps []Step
}

func (c *Chain) Add(s Step) {
	c.steps = append(c.steps, s)
}

func (c *Chain) Run(x string) string {
	for _, s := range c.steps {
		x = s.Change(x)
	}
	return x
}
`
	noSign(t, map[string]string{"a.go": src}, "observer")
}

func TestAListFilledItselfIsNotObserver(t *testing.T) {
	src := `package a

type Job interface {
	Do()
}

type Once struct{}

func (o *Once) Do() {}

type Desk struct {
	jobs []Job
}

func (d *Desk) Prepare() {
	d.jobs = append(d.jobs, &Once{})
}

func (d *Desk) Work() {
	for _, j := range d.jobs {
		j.Do()
	}
}
`
	noSign(t, map[string]string{"a.go": src}, "observer")
}

func TestAQueueThatIsEmptiedIsNotObserver(t *testing.T) {
	src := `package a

type Job interface {
	Do()
}

type Desk struct {
	queue []Job
}

func (d *Desk) Push(j Job) {
	d.queue = append(d.queue, j)
}

func (d *Desk) Drain() {
	for _, j := range d.queue {
		j.Do()
	}
	d.queue = nil
}
`
	noSign(t, map[string]string{"a.go": src}, "observer")

	popping := `package a

type Job interface {
	Do()
}

type Desk struct {
	queue []Job
}

func (d *Desk) Push(j Job) {
	d.queue = append(d.queue, j)
}

func (d *Desk) Drain() {
	for len(d.queue) > 0 {
		j := d.queue[0]
		d.queue = d.queue[1:]
		j.Do()
	}
}
`
	noSign(t, map[string]string{"a.go": popping}, "observer")
}

func TestAnObjectBuiltAndHandedOnIsNotNotice(t *testing.T) {
	src := `package a

type Handler func(r *Resolver)

type Resolver struct{}

func (r *Resolver) Value() int { return 0 }

type Builder struct {
	handlers []Handler
}

func (b *Builder) Add(h Handler) {
	b.handlers = append(b.handlers, h)
}

func (b *Builder) Resolve() *Resolver {
	r := &Resolver{}
	for _, h := range b.handlers {
		h(r)
	}
	return r
}
`
	noSign(t, map[string]string{"a.go": src}, "observer")
}

func TestAListReadForItsDataIsNotObserver(t *testing.T) {
	src := `package a

type Client struct {
	calls int
}

func (c *Client) Clear() { c.calls = 0 }

type Collector struct {
	clients []*Client
}

func (co *Collector) Add(c *Client) {
	co.clients = append(co.clients, c)
}

func (co *Collector) Reset() {
	for _, c := range co.clients {
		c.Clear()
	}
}

func (co *Collector) Total() int {
	sum := 0
	for _, c := range co.clients {
		sum += c.calls
	}
	return sum
}
`
	noSign(t, map[string]string{"a.go": src}, "observer")
}

func TestAListByItsValueOnlyIsNotObserver(t *testing.T) {
	src := `package a

type Names struct {
	names []string
}

func (n *Names) Add(name string) {
	n.names = append(n.names, name)
}

func (n *Names) PrintAll() {
	for _, one := range n.names {
		print(one)
	}
}
`
	noSign(t, map[string]string{"a.go": src}, "observer")
}

func TestAGetterOfTheKeptObjectsIsNotObserver(t *testing.T) {
	src := `package a

type Shape interface {
	Area() int
}

type Circle struct{}

func (c *Circle) Area() int { return 1 }

type Desk struct {
	shapes map[string]Shape
	list   []Shape
}

func (d *Desk) Add(name string, s Shape) {
	d.shapes[name] = s
	d.list = append(d.list, s)
}

func (d *Desk) Get(name string) Shape {
	return d.shapes[name]
}

func (d *Desk) DrawAll() {
	for _, s := range d.list {
		s.Area()
	}
}
`
	noSign(t, map[string]string{"a.go": src}, "observer")
}

func TestAListReturnedWholeIsNotObserver(t *testing.T) {
	// returning the kept list itself reads the objects out: a getter, not a subject
	src := `package a

type Listener interface {
	Notify()
}

type Subject struct {
	listeners []Listener
}

func (s *Subject) Add(l Listener) {
	s.listeners = append(s.listeners, l)
}

func (s *Subject) GetListeners() []Listener {
	return s.listeners
}

func (s *Subject) Notify() {
	for _, l := range s.listeners {
		l.Notify()
	}
}
`
	noSign(t, map[string]string{"a.go": src}, "observer")
}

func TestANamedMapTypeOfListsIsObserver(t *testing.T) {
	src := `package a

type Hook interface {
	Levels() []string
	Fire(entry string) error
}

type LevelHooks map[string][]Hook

func (hooks LevelHooks) Add(hook Hook) {
	for _, level := range hook.Levels() {
		hooks[level] = append(hooks[level], hook)
	}
}

func (hooks LevelHooks) Fire(level string, entry string) error {
	for _, hook := range hooks[level] {
		if err := hook.Fire(entry); err != nil {
			return err
		}
	}
	return nil
}
`
	oneSign(t, map[string]string{"a.go": src}, "observer", "a.LevelHooks", []string{"a.LevelHooks"})
}

func TestASingleKeptFunctionIsObserver(t *testing.T) {
	src := `package a

type Watcher struct {
	onChange func(string)
}

func (w *Watcher) OnChange(run func(string)) {
	w.onChange = run
}

func (w *Watcher) Watch() {
	for {
		event := <-events
		if w.onChange != nil {
			w.onChange(event)
		}
	}
}

var events = make(chan string)
`
	oneSign(t, map[string]string{"a.go": src}, "observer", "a.Watcher", []string{"a.Watcher"})
}

func TestAFunctionSetButNotLoopCalledIsNotObserver(t *testing.T) {
	src := `package a

type Watcher struct {
	onChange func(string)
}

func (w *Watcher) OnChange(run func(string)) {
	w.onChange = run
}

func (w *Watcher) Notify(event string) {
	if w.onChange != nil {
		w.onChange(event)
	}
}
`
	noSign(t, map[string]string{"a.go": src}, "observer")
}

func TestAOneShotHookInARetryLoopIsNotObserver(t *testing.T) {
	src := `package a

type Pool struct {
	onFirstConn func(int)
}

func (p *Pool) SetOnFirstConn(fn func(int)) {
	p.onFirstConn = fn
}

func (p *Pool) Get() (int, error) {
	for i := 0; i < 1000; i++ {
		if p.onFirstConn != nil {
			p.onFirstConn(1)
		}
		return 1, nil
	}
	return 0, nil
}
`
	noSign(t, map[string]string{"a.go": src}, "observer")
}

func same(t *testing.T, got, want any) {
	t.Helper()
	if !reflect.DeepEqual(got, want) {
		t.Errorf("got %v, want %v", got, want)
	}
}

func readProject(t *testing.T, files map[string]string) *reader.Project {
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
	return reader.Read(root, []string{"."})
}

func signsOf(t *testing.T, files map[string]string, kind string) []reader.Group {
	t.Helper()
	p := readProject(t, files)
	p.Run(signList())
	same(t, len(p.Bad), 0)
	var out []reader.Group
	for _, rec := range p.Records {
		for _, one := range reader.GroupsByRecord[rec.Name] {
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

func signList() []reader.Sign { return []reader.Sign{New()} }
