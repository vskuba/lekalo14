package main

import "testing"

func TestALazyLoadedGetter(t *testing.T) {
	src := `package a

type Expensive struct{}

func NewExpensive() *Expensive {
	return &Expensive{}
}

type Service struct {
	expensive *Expensive
}

func (s *Service) Expensive() *Expensive {
	if s.expensive == nil {
		s.expensive = NewExpensive()
	}
	return s.expensive
}
`
	oneSign(t, map[string]string{"a.go": src}, "lazy_load", "a.Service", []string{"a.Service"})
}

func TestALazyLoadedWithEarlyReturn(t *testing.T) {
	src := `package a

type Expensive struct{}

type Service struct {
	expensive *Expensive
}

func (s *Service) Expensive() *Expensive {
	if s.expensive != nil {
		return s.expensive
	}
	s.expensive = &Expensive{}
	return s.expensive
}
`
	oneSign(t, map[string]string{"a.go": src}, "lazy_load", "a.Service", []string{"a.Service"})
}

func TestASyncOnceLazyLoad(t *testing.T) {
	src := `package a

import "sync"

type Expensive struct{}

type Service struct {
	once      sync.Once
	expensive *Expensive
}

func (s *Service) Expensive() *Expensive {
	s.once.Do(func() {
		s.expensive = &Expensive{}
	})
	return s.expensive
}
`
	oneSign(t, map[string]string{"a.go": src}, "lazy_load", "a.Service", []string{"a.Service"})
}

func TestALazyLoadWithKeyIsNotLazyLoad(t *testing.T) {
	src := `package a

type Expensive struct{}

type Service struct {
	expensive *Expensive
}

func (s *Service) ExpensiveFor(key string) *Expensive {
	if s.expensive == nil {
		s.expensive = &Expensive{}
	}
	return s.expensive
}
`
	noSign(t, map[string]string{"a.go": src}, "lazy_load")
}

func TestAPlainGetterIsNotLazyLoad(t *testing.T) {
	src := `package a

type Expensive struct{}

type Service struct {
	expensive *Expensive
}

func (s *Service) SetExpensive(e *Expensive) {
	s.expensive = e
}

func (s *Service) Expensive() *Expensive {
	return s.expensive
}
`
	noSign(t, map[string]string{"a.go": src}, "lazy_load")
}

func TestAGetterWithErrorIsNotLazyLoad(t *testing.T) {
	src := `package a

type Expensive struct{}

type Service struct {
	expensive *Expensive
}

func (s *Service) Expensive() (*Expensive, error) {
	if s.expensive == nil {
		s.expensive = &Expensive{}
	}
	return s.expensive, nil
}
`
	noSign(t, map[string]string{"a.go": src}, "lazy_load")
}

func TestALazyLoadFromAnotherFieldIsNotLazyLoad(t *testing.T) {
	src := `package a

type Expensive struct{}

type Service struct {
	expensive *Expensive
	backup    *Expensive
}

func (s *Service) Expensive() *Expensive {
	if s.expensive == nil {
		s.expensive = s.backup
	}
	return s.expensive
}
`
	noSign(t, map[string]string{"a.go": src}, "lazy_load")
}
