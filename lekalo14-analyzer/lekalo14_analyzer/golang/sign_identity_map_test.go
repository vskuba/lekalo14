package main

import "testing"

func TestAnIdentityMap(t *testing.T) {
	src := `package a

type User struct {
	ID int
}

type UserStore interface {
	Load(id int) (*User, error)
}

type UserCache struct {
	users map[int]*User
	store UserStore
}

func (c *UserCache) Get(id int) (*User, error) {
	if u, ok := c.users[id]; ok {
		return u, nil
	}
	u, err := c.store.Load(id)
	if err != nil {
		return nil, err
	}
	c.users[id] = u
	return u, nil
}
`
	oneSign(t, map[string]string{"a.go": src}, "identity_map", "a.UserCache", []string{"a.UserCache"})
}

func TestAnIdentityMapThroughConversion(t *testing.T) {
	src := `package a

type User struct {
	ID int64
}

type UserStore interface {
	Load(id int64) (*User, error)
}

type UserCache struct {
	users map[int64]*User
	store UserStore
}

func (c *UserCache) Get(id int) (*User, error) {
	key := int64(id)
	if u, ok := c.users[key]; ok {
		return u, nil
	}
	u, err := c.store.Load(int64(id))
	if err != nil {
		return nil, err
	}
	c.users[int64(id)] = u
	return u, nil
}
`
	oneSign(t, map[string]string{"a.go": src}, "identity_map", "a.UserCache", []string{"a.UserCache"})
}

func TestAPutOnlyMapIsNotIdentityMap(t *testing.T) {
	src := `package a

type User struct {
	ID int
}

type UserCache struct {
	users map[int]*User
}

func (c *UserCache) Put(u *User) {
	c.users[u.ID] = u
}

func (c *UserCache) Get(id int) *User {
	return c.users[id]
}
`
	noSign(t, map[string]string{"a.go": src}, "identity_map")
}

func TestADirectLoadWithoutKeepingIsNotIdentityMap(t *testing.T) {
	src := `package a

type User struct {
	ID int
}

type UserStore interface {
	Load(id int) (*User, error)
}

type UserService struct {
	store UserStore
}

func (s *UserService) Get(id int) (*User, error) {
	return s.store.Load(id)
}
`
	noSign(t, map[string]string{"a.go": src}, "identity_map")
}

func TestAStoreFromParameterIsNotIdentityMap(t *testing.T) {
	src := `package a

type User struct {
	ID int
}

type UserCache struct {
	users map[int]*User
}

func (c *UserCache) Get(id int, u *User) *User {
	if _, ok := c.users[id]; ok {
		return c.users[id]
	}
	c.users[id] = u
	return u
}
`
	noSign(t, map[string]string{"a.go": src}, "identity_map")
}
