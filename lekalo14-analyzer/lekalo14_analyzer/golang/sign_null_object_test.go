package main

import "testing"

func TestANullObjectWithSibling(t *testing.T) {
	src := `package a

type Logger struct{}

func (l *Logger) Log(msg string) {}

func (l *Logger) Flush() error { return nil }

type NullLogger struct {
	Logger
}

func (n *NullLogger) Log(msg string) {}

func (n *NullLogger) Flush() error { return nil }

type RealLogger struct {
	Logger
	logs []string
}

func (r *RealLogger) Log(msg string) {
	r.logs = append(r.logs, msg)
}

func (r *RealLogger) Flush() error { return nil }
`
	oneSign(t, map[string]string{"a.go": src}, "null_object", "a.Logger", []string{"a.NullLogger", "a.RealLogger"})
}

func TestNeutralValuesAreNullObject(t *testing.T) {
	src := `package a

type Handler struct{}

func (h *Handler) Enabled() bool { return false }

func (h *Handler) Count() int { return 0 }

func (h *Handler) Message() string { return "" }

func (h *Handler) Items() []string { return []string{} }

type NullHandler struct {
	Handler
}

func (n *NullHandler) Enabled() bool { return false }

func (n *NullHandler) Count() int { return 0 }

func (n *NullHandler) Message() string { return "" }

func (n *NullHandler) Items() []string { return []string{} }

type RealHandler struct {
	Handler
}

func (r *RealHandler) Enabled() bool { return true }

func (r *RealHandler) Count() int { return 1 }

func (r *RealHandler) Message() string { return "ok" }

func (r *RealHandler) Items() []string { return []string{"x"} }
`
	oneSign(t, map[string]string{"a.go": src}, "null_object", "a.Handler", []string{"a.NullHandler", "a.RealHandler"})
}

func TestNoSiblingIsNotNullObject(t *testing.T) {
	src := `package a

type Logger struct{}

func (l *Logger) Log(msg string) {}

type NullLogger struct {
	Logger
}

func (n *NullLogger) Log(msg string) {}
`
	noSign(t, map[string]string{"a.go": src}, "null_object")
}

func TestParentWithWorkIsNotNullObject(t *testing.T) {
	src := `package a

type Logger struct {
	logs []string
}

func (l *Logger) Log(msg string) {
	l.logs = append(l.logs, msg)
}

type NullLogger struct {
	Logger
}

func (n *NullLogger) Log(msg string) {}

type RealLogger struct {
	Logger
}

func (r *RealLogger) Log(msg string) {
	r.logs = append(r.logs, msg)
}
`
	noSign(t, map[string]string{"a.go": src}, "null_object")
}

func TestReturningTheArgumentIsWork(t *testing.T) {
	src := `package a

type Passer struct{}

func (p *Passer) Pass(v int) int { return 0 }

type NullPasser struct {
	Passer
}

func (n *NullPasser) Pass(v int) int {
	return v
}

type RealPasser struct {
	Passer
}

func (r *RealPasser) Pass(v int) int {
	return v + 1
}
`
	noSign(t, map[string]string{"a.go": src}, "null_object")
}

func TestMissingOneMethodIsNotNullObject(t *testing.T) {
	src := `package a

type Logger struct{}

func (l *Logger) Log(msg string) {}

func (l *Logger) Flush() error { return nil }

type NullLogger struct {
	Logger
}

func (n *NullLogger) Log(msg string) {}

type RealLogger struct {
	Logger
}

func (r *RealLogger) Log(msg string) {
	println(msg)
}

func (r *RealLogger) Flush() error { return nil }
`
	noSign(t, map[string]string{"a.go": src}, "null_object")
}
