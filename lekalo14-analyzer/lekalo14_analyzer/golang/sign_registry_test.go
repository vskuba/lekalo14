package main

import "testing"

func TestAHandlerRegistry(t *testing.T) {
	src := `package a

type Handler interface {
	Serve()
	Name() string
}

type HandlerImpl struct {
	name string
}

func (h *HandlerImpl) Serve()            {}
func (h *HandlerImpl) Name() string      { return h.name }

type Registry struct {
	handlers map[string]Handler
}

func (r *Registry) Register(h Handler) {
	r.handlers[h.Name()] = h
}

func (r *Registry) Get(name string) Handler {
	return r.handlers[name]
}
`
	oneSign(t, map[string]string{"a.go": src}, "registry", "a.Registry", []string{"a.HandlerImpl", "a.Registry"})
}

func TestANamedRegistry(t *testing.T) {
	src := `package a

type Handler interface {
	Serve()
}

type NamedHandler struct {
	Name string
}

func (h *NamedHandler) Serve() {}

type Registry struct {
	handlers map[string]Handler
}

func (r *Registry) Register(h *NamedHandler) {
	r.handlers[h.Name] = h
}

func (r *Registry) Get(name string) Handler {
	return r.handlers[name]
}
`
	oneSign(t, map[string]string{"a.go": src}, "registry", "a.Registry", []string{"a.NamedHandler", "a.Registry"})
}

func TestAFunctionRegistry(t *testing.T) {
	src := `package a

type Actions struct {
	actions map[string]func()
}

func (a *Actions) Register(name string, fn func()) {
	a.actions[name] = fn
}

func (a *Actions) Get(name string) func() {
	return a.actions[name]
}
`
	oneSign(t, map[string]string{"a.go": src}, "registry", "a.Actions", []string{"a.Actions"})
}

func TestACommaOkGetterRegistry(t *testing.T) {
	src := `package a

type Plugin interface {
	Run()
	ID() string
}

type Store struct {
	plugins map[string]Plugin
}

func (s *Store) Add(p Plugin) {
	s.plugins[p.ID()] = p
}

type PluginImpl struct{}

func (p *PluginImpl) Run()        {}
func (p *PluginImpl) ID() string  { return "plugin" }

func (s *Store) Get(name string) (Plugin, bool) {
	v, ok := s.plugins[name]
	if !ok {
		return nil, false
	}
	return v, true
}
`
	oneSign(t, map[string]string{"a.go": src}, "registry", "a.Store", []string{"a.PluginImpl", "a.Store"})
}

func TestAnIntKeyedMapIsNotRegistry(t *testing.T) {
	src := `package a

type Handler interface {
	Serve()
}

type Registry struct {
	handlers map[int]Handler
}

func (r *Registry) Register(id int, h Handler) {
	r.handlers[id] = h
}

func (r *Registry) Get(id int) Handler {
	return r.handlers[id]
}
`
	noSign(t, map[string]string{"a.go": src}, "registry")
}

func TestAPlainDataMapIsNotRegistry(t *testing.T) {
	src := `package a

type Config struct {
	values map[string]int
}

func (c *Config) Set(key string, v int) {
	c.values[key] = v
}

func (c *Config) Get(key string) int {
	return c.values[key]
}
`
	noSign(t, map[string]string{"a.go": src}, "registry")
}

func TestACacheThatMakesMissingEntryIsNotRegistry(t *testing.T) {
	src := `package a

type Thing interface {
	Do()
}

type Cache struct {
	items map[string]Thing
}

func (c *Cache) Put(k string, t Thing) {
	c.items[k] = t
}

func (c *Cache) Get(k string) Thing {
	if t, ok := c.items[k]; ok {
		return t
	}
	t := &ThingImpl{}
	c.items[k] = t
	return t
}

type ThingImpl struct{}

func (t *ThingImpl) Do() {}
`
	noSign(t, map[string]string{"a.go": src}, "registry")
}

func TestAConstructorOnlyMapIsNotRegistry(t *testing.T) {
	src := `package a

type Handler interface {
	Serve()
}

func NewRegistry(handlers map[string]Handler) *Registry {
	return &Registry{handlers: handlers}
}

type Registry struct {
	handlers map[string]Handler
}

func (r *Registry) Get(name string) Handler {
	return r.handlers[name]
}
`
	noSign(t, map[string]string{"a.go": src}, "registry")
}

func TestAConstantKeyIsNotRegistry(t *testing.T) {
	src := `package a

type Handler interface {
	Serve()
}

type Registry struct {
	handlers map[string]Handler
}

func (r *Registry) Register(h Handler) {
	r.handlers["default"] = h
}

func (r *Registry) Get(name string) Handler {
	return r.handlers[name]
}
`
	noSign(t, map[string]string{"a.go": src}, "registry")
}

func TestABlankValueIsNotRegistry(t *testing.T) {
	src := `package a

type Handler interface {
	Serve()
}

type Registry struct {
	handlers map[string]Handler
}

func (r *Registry) Register(name string) {
	r.handlers[name] = &DefaultHandler{}
}

type DefaultHandler struct{}

func (h *DefaultHandler) Serve() {}

func (r *Registry) Get(name string) Handler {
	return r.handlers[name]
}
`
	noSign(t, map[string]string{"a.go": src}, "registry")
}

func TestNoGetterIsNotRegistry(t *testing.T) {
	src := `package a

type Handler interface {
	Serve()
}

type Registry struct {
	handlers map[string]Handler
}

func (r *Registry) Register(name string, h Handler) {
	r.handlers[name] = h
}
`
	noSign(t, map[string]string{"a.go": src}, "registry")
}
