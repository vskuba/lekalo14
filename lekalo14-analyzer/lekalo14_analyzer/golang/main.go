// The entry point of the Go reader: reads the facts of a project and writes them as JSON.
package main

import (
	"encoding/json"
	"fmt"
	"os"

	"lekalo14/analyzer/golang/reader"
)

func main() {
	if len(os.Args) < 4 {
		fmt.Fprintln(os.Stderr, "usage: scan_go ROOT OUT DIR [DIR ...]")
		os.Exit(2)
	}
	project := reader.Read(os.Args[1], os.Args[3:])
	project.Run(allSigns())
	text, err := json.Marshal(project.Records)
	if err == nil {
		err = os.WriteFile(os.Args[2], text, 0o644)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	fmt.Printf("%d files, %d records, bad %d\n", project.Files, len(project.Records), len(project.Bad))
	for _, one := range project.Bad {
		fmt.Println(one)
	}
}
