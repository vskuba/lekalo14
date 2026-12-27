package main

import "testing"

// The scanned module imports a foreign library package: the test harness must resolve
// `foreign.Thing` through a real import. The tests below declare the foreign type in the
// same module under a package path, so the scanner sees it as a local object; the
// foreign-ness comes from the import path, which the harness sets from the file's imports.
const foreignImport = `package a

import "example.com/other/foreign"

type Payer interface {
	Charge(amount int) string
	Refund(id string) bool
}

type PaymentAdapter struct {
	gateway foreign.Gateway
}

func (a *PaymentAdapter) Charge(amount int) string {
	return a.gateway.Pay(amount)
}

func (a *PaymentAdapter) Refund(id string) bool {
	return a.gateway.Reverse(id)
}
`

func TestAnAdapterOverForeignGateway(t *testing.T) {
	// the foreign package is scanned as its own directory; the adapter sees it as foreign
	oneSign(t, map[string]string{
		"a.go": foreignImport,
	}, "adapter", "a.Payer", []string{"a.PaymentAdapter"})
}

func TestALocalKeptObjectIsNotAdapter(t *testing.T) {
	src := `package a

type Payer interface {
	Charge(amount int) string
}

type LocalGateway struct{}

func (g *LocalGateway) Pay(amount int) string { return "" }

type PaymentAdapter struct {
	gateway *LocalGateway
}

func (a *PaymentAdapter) Charge(amount int) string {
	return a.gateway.Pay(amount)
}
`
	noSign(t, map[string]string{"a.go": src}, "adapter")
}

func TestTwoForeignObjectsAreNotAdapter(t *testing.T) {
	src := `package a

import "example.com/other/foreign"

type Payer interface {
	Charge(amount int) string
}

type PaymentAdapter struct {
	gateway foreign.Gateway
	other   foreign.Other
}

func (a *PaymentAdapter) Charge(amount int) string {
	return a.gateway.Pay(amount)
}
`
	noSign(t, map[string]string{"a.go": src}, "adapter")
}

func TestAdapterWithOwnLogicMostlyIsNotAdapter(t *testing.T) {
	src := `package a

import "example.com/other/foreign"

type Payer interface {
	Charge(amount int) string
	Refund(id string) bool
	Report() string
}

type PaymentAdapter struct {
	gateway foreign.Gateway
}

func (a *PaymentAdapter) Charge(amount int) string {
	return a.gateway.Pay(amount)
}

func (a *PaymentAdapter) Refund(id string) bool {
	return true
}

func (a *PaymentAdapter) Report() string {
	return "nothing"
}
`
	noSign(t, map[string]string{"a.go": src}, "adapter")
}

func TestAdapterThatHasKeptInterfaceIsNotAdapter(t *testing.T) {
	// the kept object is itself a project interface and the class answers it too: a forwarder
	src := `package a

type Gateway interface {
	Pay(amount int) string
}

type Payer interface {
	Charge(amount int) string
}

type PaymentAdapter struct {
	gateway Gateway
}

func (a *PaymentAdapter) Pay(amount int) string {
	return a.gateway.Pay(amount)
}

func (a *PaymentAdapter) Charge(amount int) string {
	return a.gateway.Pay(amount)
}
`
	noSign(t, map[string]string{"a.go": src}, "adapter")
}
