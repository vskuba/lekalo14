package main

import (
	"lekalo14/analyzer/golang/reader"
	active_record "lekalo14/analyzer/signs/active_record"
	"lekalo14/analyzer/signs/adapter"
	data_transfer_object "lekalo14/analyzer/signs/data_transfer_object"
	domain_model "lekalo14/analyzer/signs/domain_model"
	lazy_load "lekalo14/analyzer/signs/lazy_load"
	"lekalo14/analyzer/signs/observer"
	page_controller "lekalo14/analyzer/signs/page_controller"
	"lekalo14/analyzer/signs/registry"
)

// allSigns names every sign of the language in the order it runs.
func allSigns() []reader.Sign {
	return []reader.Sign{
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
