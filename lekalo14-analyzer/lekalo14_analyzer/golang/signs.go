package main

import (
	"lekalo14/analyzer/golang/reader"
	active_record "lekalo14/analyzer/signs/active_record"
	"lekalo14/analyzer/signs/adapter"
	chain_of_responsibility "lekalo14/analyzer/signs/chain_of_responsibility"
	composite "lekalo14/analyzer/signs/composite"
	data_transfer_object "lekalo14/analyzer/signs/data_transfer_object"
	decorator "lekalo14/analyzer/signs/decorator"
	domain_model "lekalo14/analyzer/signs/domain_model"
	lazy_load "lekalo14/analyzer/signs/lazy_load"
	"lekalo14/analyzer/signs/observer"
	page_controller "lekalo14/analyzer/signs/page_controller"
	proxy "lekalo14/analyzer/signs/proxy"
	"lekalo14/analyzer/signs/registry"
	singleton "lekalo14/analyzer/signs/singleton"
	visitor "lekalo14/analyzer/signs/visitor"
)

// allSigns names every sign of the language in the order it runs.
func allSigns() []reader.Sign {
	return []reader.Sign{
		singleton.New(),
		visitor.New(),
		composite.New(),
		decorator.New(),
		proxy.New(),
		chain_of_responsibility.New(),
		active_record.New(),
		adapter.New(),
		data_transfer_object.New(),
		domain_model.New(),
		lazy_load.New(),
		observer.New(),
		page_controller.New(),
		registry.New(),
	}
}
