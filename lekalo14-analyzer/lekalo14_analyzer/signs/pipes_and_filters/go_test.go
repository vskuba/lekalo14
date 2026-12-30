package pipesandfilters

import (
	"lekalo14/analyzer/golang/reader"
	"os"
	"path/filepath"
	"reflect"
	"sort"
	"strings"
	"testing"
)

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
