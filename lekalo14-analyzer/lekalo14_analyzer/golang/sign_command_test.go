package main

import "testing"

func TestAQueuedCommands(t *testing.T) {
	src := `package a

type Command interface {
	Execute()
}

type SendEmail struct {
	to string
}

func (c *SendEmail) Execute() { println(c.to) }

type DeleteFile struct {
	path string
}

func (c *DeleteFile) Execute() { println(c.path) }

type Invoker struct {
	queue []Command
}

func (i *Invoker) Queue(c Command) {
	i.queue = append(i.queue, c)
}

func (i *Invoker) RunAll() {
	for _, c := range i.queue {
		c.Execute()
	}
}
`
	oneSign(t, map[string]string{"a.go": src}, "command", "a.Command", []string{"a.DeleteFile", "a.SendEmail"})
}

func TestAPoppedCommands(t *testing.T) {
	src := `package a

type Command interface {
	Execute()
}

type SendEmail struct {
	to string
}

func (c *SendEmail) Execute() { println(c.to) }

type DeleteFile struct {
	path string
}

func (c *DeleteFile) Execute() { println(c.path) }

type Invoker struct {
	queue []Command
}

func (i *Invoker) Queue(c Command) {
	i.queue = append(i.queue, c)
}

func (i *Invoker) Drain() {
	for len(i.queue) > 0 {
		c := i.queue[0]
		i.queue = i.queue[1:]
		c.Execute()
	}
}
`
	oneSign(t, map[string]string{"a.go": src}, "command", "a.Command", []string{"a.DeleteFile", "a.SendEmail"})
}

func TestASingleCommand(t *testing.T) {
	src := `package a

type Command interface {
	Execute()
}

type SendEmail struct {
	to string
}

func (c *SendEmail) Execute() { println(c.to) }

type DeleteFile struct {
	path string
}

func (c *DeleteFile) Execute() { println(c.path) }

type Invoker struct {
	cmd Command
}

func (i *Invoker) SetCommand(c Command) {
	i.cmd = c
}

func (i *Invoker) Run() {
	i.cmd.Execute()
}
`
	oneSign(t, map[string]string{"a.go": src}, "command", "a.Command", []string{"a.DeleteFile", "a.SendEmail"})
}

func TestPickedByNameIsNotCommand(t *testing.T) {
	src := `package a

type Command interface {
	Execute()
}

type SendEmail struct {
	to string
}

func (c *SendEmail) Execute() { println(c.to) }

type DeleteFile struct {
	path string
}

func (c *DeleteFile) Execute() { println(c.path) }

type Invoker struct {
	commands map[string]Command
}

func (i *Invoker) Register(name string, c Command) {
	i.commands[name] = c
}

func (i *Invoker) Run(name string) {
	i.commands[name].Execute()
}
`
	noSign(t, map[string]string{"a.go": src}, "command")
}

func TestOneImplementorIsNotCommand(t *testing.T) {
	src := `package a

type Command interface {
	Execute()
}

type SendEmail struct {
	to string
}

func (c *SendEmail) Execute() { println(c.to) }

type Invoker struct {
	queue []Command
}

func (i *Invoker) Queue(c Command) {
	i.queue = append(i.queue, c)
}

func (i *Invoker) RunAll() {
	for _, c := range i.queue {
		c.Execute()
	}
}
`
	noSign(t, map[string]string{"a.go": src}, "command")
}

func TestFieldlessImplementorsAreNotCommand(t *testing.T) {
	src := `package a

type Command interface {
	Execute()
}

type SendEmail struct{}

func (c *SendEmail) Execute() {}

type DeleteFile struct{}

func (c *DeleteFile) Execute() {}

type Invoker struct {
	queue []Command
}

func (i *Invoker) Queue(c Command) {
	i.queue = append(i.queue, c)
}

func (i *Invoker) RunAll() {
	for _, c := range i.queue {
		c.Execute()
	}
}
`
	noSign(t, map[string]string{"a.go": src}, "command")
}

func TestConstructorOnlyCommandIsNotCommand(t *testing.T) {
	src := `package a

type Command interface {
	Execute()
}

type SendEmail struct {
	to string
}

func (c *SendEmail) Execute() { println(c.to) }

type DeleteFile struct {
	path string
}

func (c *DeleteFile) Execute() { println(c.path) }

type Invoker struct {
	cmd Command
}

func NewInvoker(c Command) *Invoker {
	return &Invoker{cmd: c}
}

func (i *Invoker) Run() {
	i.cmd.Execute()
}
`
	noSign(t, map[string]string{"a.go": src}, "command")
}

func TestACloserIsNotCommand(t *testing.T) {
	src := `package a

type Closer interface {
	Close() error
}

type FileHandle struct {
	name string
}

func (f *FileHandle) Close() error { return nil }

type Socket struct {
	addr string
}

func (s *Socket) Close() error { return nil }

type Invoker struct {
	queue []Closer
}

func (i *Invoker) Queue(c Closer) {
	i.queue = append(i.queue, c)
}

func (i *Invoker) RunAll() {
	for _, c := range i.queue {
		c.Close()
	}
}
`
	noSign(t, map[string]string{"a.go": src}, "command")
}

func TestAnErrorContractIsNotCommand(t *testing.T) {
	src := `package a

type Describer interface {
	Error() string
}

type FailA struct {
	msg string
}

func (f *FailA) Error() string { return f.msg }

type FailB struct {
	msg string
}

func (f *FailB) Error() string { return f.msg }

type Invoker struct {
	queue []Describer
}

func (i *Invoker) Queue(c Describer) {
	i.queue = append(i.queue, c)
}

func (i *Invoker) RunAll() {
	for _, c := range i.queue {
		println(c.Error())
	}
}
`
	noSign(t, map[string]string{"a.go": src}, "command")
}
