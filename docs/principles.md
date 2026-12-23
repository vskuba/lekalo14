# Principles — what the package promises

> Every file of a project has one declared pattern, every pattern has a checked structure, and every link between patterns is checked from both ends.

1. **Registry.** Every pattern is declared in one registry; a file without a pattern is an error.
2. **Structure and lint.** A pattern describes the structure of its files and carries the rules that check it.
3. **Links are checked.** Rules cover the links between patterns as far as a machine can decide them.
4. **A change pulls its neighbours.** Changing a file names the files of linked patterns to check again.
5. **Exactly one pattern per file.** Two matching patterns are an error, like none.
6. **A link is data.** It is declared in the pattern, not hidden in the code of a rule.
7. **A link has two ends.** A reference to nothing is an error; so is a file that must be referenced and is not.
8. **Exact answers only.** No scores, network, clock or randomness: one tree, one answer.
9. **A check is proven.** Every rule carries a good sample it accepts and a bad sample it must catch.
10. **An error says what to do.** File, line, what was expected, what was found, how to fix it.
11. **An exception is visible.** It names a rule and a reason; an exception nothing needs is an error.
12. **Old debt only shrinks.** Known findings are recorded when a project joins; new ones fail, and a paid one must leave the record.
13. **A pattern is checked as a pattern.** Its page is generated from its declaration, so the two cannot disagree.
14. **The package obeys itself.** Its own files have patterns and its own tests call the same function.
