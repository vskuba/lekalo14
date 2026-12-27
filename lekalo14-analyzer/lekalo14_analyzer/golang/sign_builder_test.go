package main

import "testing"

func TestAFluentBuilder(t *testing.T) {
	src := `package a

type Product struct {
	Name string
	Price int
	Owner string
}

type ProductBuilder struct {
	name  string
	price int
	owner string
}

func (b *ProductBuilder) WithName(name string) *ProductBuilder {
	b.name = name
	return b
}

func (b *ProductBuilder) WithPrice(price int) *ProductBuilder {
	b.price = price
	return b
}

func (b *ProductBuilder) WithOwner(owner string) *ProductBuilder {
	b.owner = owner
	return b
}

func (b *ProductBuilder) Build() *Product {
	return &Product{Name: b.name, Price: b.price, Owner: b.owner}
}
`
	oneSign(t, map[string]string{"a.go": src}, "builder", "a.ProductBuilder", []string{"a.Product", "a.ProductBuilder"})
}

func TestACopyBuilder(t *testing.T) {
	src := `package a

type Order struct {
	Items []string
	Buyer string
	Address string
}

type OrderBuilder struct {
	items   []string
	buyer   string
	address string
}

func (b OrderBuilder) WithBuyer(buyer string) OrderBuilder {
	c := b
	c.buyer = buyer
	return c
}

func (b OrderBuilder) WithAddress(address string) OrderBuilder {
	c := b
	c.address = address
	return c
}

func (b OrderBuilder) WithItem(item string) OrderBuilder {
	c := b
	c.items = append(c.items, item)
	return c
}

func (b OrderBuilder) Build() *Order {
	return &Order{Items: b.items, Buyer: b.buyer, Address: b.address}
}
`
	oneSign(t, map[string]string{"a.go": src}, "builder", "a.OrderBuilder", []string{"a.Order", "a.OrderBuilder"})
}

func TestAConstructorBuilder(t *testing.T) {
	src := `package a

type Server struct {
	Host string
	Port int
	Cert string
}

func NewServer(host string, port int, cert string) *Server {
	return &Server{Host: host, Port: port, Cert: cert}
}

type ServerBuilder struct {
	host string
	port int
	cert string
}

func (b *ServerBuilder) WithHost(host string) *ServerBuilder {
	b.host = host
	return b
}

func (b *ServerBuilder) WithPort(port int) *ServerBuilder {
	b.port = port
	return b
}

func (b *ServerBuilder) WithCert(cert string) *ServerBuilder {
	b.cert = cert
	return b
}

func (b *ServerBuilder) Build() *Server {
	return NewServer(b.host, b.port, b.cert)
}
`
	oneSign(t, map[string]string{"a.go": src}, "builder", "a.ServerBuilder", []string{"a.Server", "a.ServerBuilder"})
}

func TestFluentSettersWithoutMakerAreNotBuilder(t *testing.T) {
	src := `package a

type Config struct {
	Timeout int
	Retries int
	Token string
}

func (c *Config) WithTimeout(timeout int) *Config {
	c.Timeout = timeout
	return c
}

func (c *Config) WithRetries(retries int) *Config {
	c.Retries = retries
	return c
}

func (c *Config) WithToken(token string) *Config {
	c.Token = token
	return c
}
`
	noSign(t, map[string]string{"a.go": src}, "builder")
}

func TestTextOnlyMakerIsNotBuilder(t *testing.T) {
	src := `package a

type Request struct {
	URL string
	Method string
	Body string
}

type RequestBuilder struct {
	url    string
	method string
	body   string
}

func (b *RequestBuilder) WithURL(url string) *RequestBuilder {
	b.url = url
	return b
}

func (b *RequestBuilder) WithMethod(method string) *RequestBuilder {
	b.method = method
	return b
}

func (b *RequestBuilder) WithBody(body string) *RequestBuilder {
	b.body = body
	return b
}

func (b *RequestBuilder) Build() string {
	return b.method + " " + b.url + " " + b.body
}
`
	noSign(t, map[string]string{"a.go": src}, "builder")
}

func TestTwoSettersAreNotBuilder(t *testing.T) {
	src := `package a

type Product struct {
	Name string
	Price int
}

type ProductBuilder struct {
	name  string
	price int
}

func (b *ProductBuilder) WithName(name string) *ProductBuilder {
	b.name = name
	return b
}

func (b *ProductBuilder) WithPrice(price int) *ProductBuilder {
	b.price = price
	return b
}

func (b *ProductBuilder) Build() *Product {
	return &Product{Name: b.name, Price: b.price}
}
`
	noSign(t, map[string]string{"a.go": src}, "builder")
}

func TestMakerFromOneFieldIsNotBuilder(t *testing.T) {
	src := `package a

type Product struct {
	Name string
	Price int
}

type ProductBuilder struct {
	name  string
	price int
	owner string
}

func (b *ProductBuilder) WithName(name string) *ProductBuilder {
	b.name = name
	return b
}

func (b *ProductBuilder) WithPrice(price int) *ProductBuilder {
	b.price = price
	return b
}

func (b *ProductBuilder) WithOwner(owner string) *ProductBuilder {
	b.owner = owner
	return b
}

func (b *ProductBuilder) Build() *Product {
	return &Product{Name: b.name}
}
`
	noSign(t, map[string]string{"a.go": src}, "builder")
}

func TestSetterThatBuildsFreshIsNotBuilder(t *testing.T) {
	src := `package a

type Product struct {
	Name string
	Price int
}

type ProductBuilder struct {
	name  string
	price int
	owner string
}

func (b *ProductBuilder) WithName(name string) *ProductBuilder {
	return &ProductBuilder{name: name}
}

func (b *ProductBuilder) WithPrice(price int) *ProductBuilder {
	return &ProductBuilder{price: price}
}

func (b *ProductBuilder) WithOwner(owner string) *ProductBuilder {
	return &ProductBuilder{owner: owner}
}

func (b *ProductBuilder) Build() *Product {
	return &Product{Name: b.name, Price: b.price}
}
`
	noSign(t, map[string]string{"a.go": src}, "builder")
}
