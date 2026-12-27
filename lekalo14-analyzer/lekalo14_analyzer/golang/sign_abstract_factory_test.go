package main

import "testing"

func TestTwoFactoriesWithOwnProducts(t *testing.T) {
	src := `package a

type UI interface {
	MakeButton() Button
	MakeDialog() Dialog
}

type Button interface {
	Click()
}

type Dialog interface {
	Show()
}

type WindowsButton struct{}

func (b *WindowsButton) Click() {}

type WindowsDialog struct{}

func (d *WindowsDialog) Show() {}

type MacButton struct{}

func (b *MacButton) Click() {}

type MacDialog struct{}

func (d *MacDialog) Show() {}

type WindowsFactory struct{}

func (f *WindowsFactory) MakeButton() Button {
	return &WindowsButton{}
}

func (f *WindowsFactory) MakeDialog() Dialog {
	return &WindowsDialog{}
}

type MacFactory struct{}

func (f *MacFactory) MakeButton() Button {
	return &MacButton{}
}

func (f *MacFactory) MakeDialog() Dialog {
	return &MacDialog{}
}
`
	oneSign(t, map[string]string{"a.go": src}, "abstract_factory", "a.UI", []string{"a.MacFactory", "a.WindowsFactory"})
}

func TestOneKindOnlyIsNotAbstractFactory(t *testing.T) {
	src := `package a

type Maker interface {
	MakeButton() Button
}

type Button interface {
	Click()
}

type WindowsButton struct{}

func (b *WindowsButton) Click() {}

type MacButton struct{}

func (b *MacButton) Click() {}

type WindowsFactory struct{}

func (f *WindowsFactory) MakeButton() Button {
	return &WindowsButton{}
}

type MacFactory struct{}

func (f *MacFactory) MakeButton() Button {
	return &MacButton{}
}
`
	noSign(t, map[string]string{"a.go": src}, "abstract_factory")
}

func TestSharedProductsAreNotAbstractFactory(t *testing.T) {
	src := `package a

type UI interface {
	MakeButton() Button
	MakeDialog() Dialog
}

type Button interface {
	Click()
}

type Dialog interface {
	Show()
}

type SharedButton struct{}

func (b *SharedButton) Click() {}

type SharedDialog struct{}

func (d *SharedDialog) Show() {}

type FactoryA struct{}

func (f *FactoryA) MakeButton() Button {
	return &SharedButton{}
}

func (f *FactoryA) MakeDialog() Dialog {
	return &SharedDialog{}
}

type FactoryB struct{}

func (f *FactoryB) MakeButton() Button {
	return &SharedButton{}
}

func (f *FactoryB) MakeDialog() Dialog {
	return &SharedDialog{}
}
`
	noSign(t, map[string]string{"a.go": src}, "abstract_factory")
}

func TestOneFactoryIsNotAbstractFactory(t *testing.T) {
	src := `package a

type UI interface {
	MakeButton() Button
	MakeDialog() Dialog
}

type Button interface {
	Click()
}

type Dialog interface {
	Show()
}

type WindowsButton struct{}

func (b *WindowsButton) Click() {}

type WindowsDialog struct{}

func (d *WindowsDialog) Show() {}

type WindowsFactory struct{}

func (f *WindowsFactory) MakeButton() Button {
	return &WindowsButton{}
}

func (f *WindowsFactory) MakeDialog() Dialog {
	return &WindowsDialog{}
}
`
	noSign(t, map[string]string{"a.go": src}, "abstract_factory")
}

func TestFactoryReturningDataIsNotAbstractFactory(t *testing.T) {
	src := `package a

type UI interface {
	MakeButton() Button
	Describe() string
}

type Button interface {
	Click()
}

type WindowsButton struct{}

func (b *WindowsButton) Click() {}

type MacButton struct{}

func (b *MacButton) Click() {}

type WindowsFactory struct{}

func (f *WindowsFactory) MakeButton() Button {
	return &WindowsButton{}
}

func (f *WindowsFactory) Describe() string {
	return "windows"
}

type MacFactory struct{}

func (f *MacFactory) MakeButton() Button {
	return &MacButton{}
}

func (f *MacFactory) Describe() string {
	return "mac"
}
`
	noSign(t, map[string]string{"a.go": src}, "abstract_factory")
}
